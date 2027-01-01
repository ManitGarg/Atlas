import logging

import httpx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.schemas.ai import AIChatResponse
from app.services.dashboard_service import get_dashboard_summary
from app.services.knowledge_service import search_knowledge
from app.services.study_service import get_weak_topics

logger = logging.getLogger("atlas.ai")


def build_user_context(db: Session, user_id: int, message: str) -> tuple[str, int]:
    """Assemble strictly user-scoped ATLAS context from PostgreSQL for Gemini."""
    summary = get_dashboard_summary(db, user_id)
    weak = get_weak_topics(db, user_id)[:5]
    # Search matching notes; fall back to recent notes from dashboard summary
    matched_notes = search_knowledge(db, user_id, message[:60], limit=3).notes
    notes_for_prompt = matched_notes if matched_notes else summary.recent_notes[:3]

    lines = [
        "You are ATLAS AI, a concise and practical Personal Student Operating System assistant.",
        "Use ONLY the student's context below to answer accurately. Never fabricate records.",
        "",
        f"UPCOMING ASSIGNMENTS ({len(summary.upcoming_assignments)}):",
    ]
    item_count = 0
    for a in summary.upcoming_assignments:
        lines.append(f"- {a.title} (status={a.status}, priority={a.priority}, due={a.due_date})")
        item_count += 1

    lines.append(f"\nUPCOMING EXAMS ({len(summary.upcoming_exams)}):")
    for e in summary.upcoming_exams:
        lines.append(f"- {e.title} (date={e.exam_date}, location={e.location or 'N/A'})")
        item_count += 1

    lines.append(f"\nWEAK TOPICS ({len(weak)}):")
    for w in weak:
        lines.append(
            f"- {w.subject_name}: {w.title} (status={w.status}, confidence={w.confidence_level}, reason={w.reason})"
        )
        item_count += 1

    lines.append(f"\nRELEVANT NOTES ({len(notes_for_prompt)}):")
    for n in notes_for_prompt:
        snippet = (n.content or "")[:240].replace("\n", " ")
        lines.append(f"- {n.title}: {snippet}")
        item_count += 1

    lines.append(
        "\nFINANCE SNAPSHOT (current month): "
        f"income={summary.monthly_income}, pocket_money={summary.monthly_pocket_money}, "
        f"expenses={summary.monthly_expenses}, available_balance={summary.available_balance}, "
        f"budget_limit={summary.overall_budget_limit}, utilisation_pct={summary.budget_utilisation_percentage}"
    )
    lines.append(
        f"STUDY SNAPSHOT: total_hours={summary.total_study_hours}, "
        f"last_7_days_hours={summary.last_7_days_study_hours}, "
        f"topic_completion_pct={summary.topic_completion_percentage}"
    )
    return "\n".join(lines), item_count


def chat_with_atlas_ai(db: Session, user_id: int, message: str) -> AIChatResponse:
    """Call Gemini REST API with user-scoped ATLAS context and safe error handling."""
    if settings.GEMINI_API_KEY is None or not settings.GEMINI_API_KEY.get_secret_value().strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI assistant is not configured. Set GEMINI_API_KEY to enable it.",
        )

    context_text, context_count = build_user_context(db, user_id, message)
    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.GEMINI_MODEL}:generateContent"
    )
    payload = {
        "system_instruction": {"parts": [{"text": context_text}]},
        "contents": [{"role": "user", "parts": [{"text": message}]}],
    }

    try:
        with httpx.Client(timeout=settings.GEMINI_TIMEOUT_SECONDS) as client:
            response = client.post(
                endpoint,
                headers={"x-goog-api-key": settings.GEMINI_API_KEY.get_secret_value()},
                json=payload,
            )
    except httpx.TimeoutException as exc:
        logger.warning("gemini_timeout")
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="AI assistant timed out. Please try again.",
        ) from exc
    except httpx.HTTPError as exc:
        logger.warning("gemini_network_error")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI assistant is temporarily unavailable.",
        ) from exc

    if response.status_code == 429:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="AI assistant quota exceeded. Please try again later.",
        )
    if response.status_code >= 400:
        logger.warning("gemini_upstream_error", extra={"status_code": response.status_code})
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI assistant request failed.",
        )

    data = response.json()
    try:
        reply_text = data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI assistant returned an unexpected response.",
        ) from exc

    return AIChatResponse(
        reply=reply_text,
        model=settings.GEMINI_MODEL,
        context_items_used=context_count,
    )
