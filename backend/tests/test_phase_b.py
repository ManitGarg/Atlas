"""Phase B end-to-end API tests for Academic, Knowledge, Study, Finance, Dashboard, and AI.

Never connects to `atlas_db`. Uses a disposable PostgreSQL database and a
temporary upload directory.
"""
import os
import subprocess
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.rate_limit import rate_limiter
from app.db.dependencies import get_db
from app.main import app
from app.services import ai_service

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _admin_url() -> URL:
    override = os.environ.get("ATLAS_MIGRATION_ADMIN_URL", "").strip()
    url = make_url(override) if override else make_url(settings.DATABASE_URL)
    return url.set(database="postgres")


def _app_db_name() -> str | None:
    if os.environ.get("ATLAS_MIGRATION_ADMIN_URL", "").strip():
        return None
    return make_url(settings.DATABASE_URL).database


@pytest.fixture(scope="module")
def phase_b_client(tmp_path_factory):
    admin = _admin_url()
    app_db = _app_db_name()
    db_name = f"atlas_phase_b_{uuid.uuid4().hex[:10]}"
    assert db_name.startswith("atlas_phase_b_")
    assert db_name != "atlas_db" and db_name != app_db

    admin_engine = create_engine(admin, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{db_name}"'))
    admin_engine.dispose()

    db_url = admin.set(database=db_name).render_as_string(hide_password=False)
    env = os.environ.copy()
    env["ALEMBIC_DATABASE_URL"] = db_url
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )

    upload_dir = tmp_path_factory.mktemp("atlas_uploads")
    orig_upload_dir = settings.UPLOAD_DIR
    settings.UPLOAD_DIR = str(upload_dir)

    engine = create_engine(db_url)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, upload_dir
    finally:
        settings.UPLOAD_DIR = orig_upload_dir
        app.dependency_overrides.clear()
        engine.dispose()
        cleanup = create_engine(admin, isolation_level="AUTOCOMMIT")
        with cleanup.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :db AND pid <> pg_backend_pid()"
                ),
                {"db": db_name},
            )
            conn.execute(text(f'DROP DATABASE IF EXISTS "{db_name}"'))
        cleanup.dispose()


@pytest.fixture(autouse=True)
def _reset_rl():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


def _auth_headers(client: TestClient, prefix: str) -> dict[str, str]:
    email = f"{prefix}.{uuid.uuid4().hex[:8]}@example.com"
    pw = "phase b secure passphrase"
    assert (
        client.post(
            "/api/v1/auth/register",
            json={"full_name": prefix.title(), "email": email, "password": pw},
        ).status_code
        == 201
    )
    tok = client.post(
        "/api/v1/auth/login", json={"email": email, "password": pw}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_all_domain_routes_require_authentication(phase_b_client) -> None:
    client, _ = phase_b_client
    for method, path in [
        ("GET", "/api/v1/academics/subjects"),
        ("GET", "/api/v1/academics/topics"),
        ("GET", "/api/v1/academics/assignments"),
        ("GET", "/api/v1/academics/exams"),
        ("GET", "/api/v1/academics/attendance/summary"),
        ("GET", "/api/v1/knowledge/notes"),
        ("GET", "/api/v1/knowledge/resources"),
        ("GET", "/api/v1/knowledge/search?q=test"),
        ("GET", "/api/v1/study/plans"),
        ("GET", "/api/v1/study/sessions"),
        ("GET", "/api/v1/study/weak-topics"),
        ("GET", "/api/v1/study/analytics"),
        ("GET", "/api/v1/finance/categories"),
        ("GET", "/api/v1/finance/transactions"),
        ("GET", "/api/v1/finance/balance"),
        ("GET", "/api/v1/finance/summary"),
        ("GET", "/api/v1/dashboard/summary"),
    ]:
        assert client.request(method, path).status_code == 401
    assert client.post("/api/v1/ai/chat", json={"message": "hi"}).status_code == 401


def test_academics_knowledge_study_finance_dashboard_and_isolation(
    phase_b_client,
) -> None:
    client, upload_dir = phase_b_client
    h_a = _auth_headers(client, "alice")
    h_b = _auth_headers(client, "bob")
    now = datetime.now(timezone.utc)
    today = date.today()

    # -------------------- ACADEMIC --------------------
    subj_resp = client.post(
        "/api/v1/academics/subjects",
        headers=h_a,
        json={"name": "Algorithms", "code": "CS301", "credits": "4.0"},
    )
    assert subj_resp.status_code == 201
    subj_id = subj_resp.json()["id"]

    # Duplicate subject rejected (409)
    assert (
        client.post(
            "/api/v1/academics/subjects", headers=h_a, json={"name": "Algorithms"}
        ).status_code
        == 409
    )

    # Cross-user isolation on subject
    assert client.get(f"/api/v1/academics/subjects/{subj_id}", headers=h_b).status_code == 404
    assert client.delete(f"/api/v1/academics/subjects/{subj_id}", headers=h_b).status_code == 404
    assert (
        client.post(
            "/api/v1/academics/topics",
            headers=h_b,
            json={"subject_id": subj_id, "title": "Hijacked Topic"},
        ).status_code
        == 404
    )

    # Topics
    t1 = client.post(
        "/api/v1/academics/topics",
        headers=h_a,
        json={"subject_id": subj_id, "title": "Dynamic Programming", "confidence_level": 2},
    ).json()
    t2 = client.post(
        "/api/v1/academics/topics",
        headers=h_a,
        json={"subject_id": subj_id, "title": "Graph Theory", "status": "completed", "confidence_level": 5},
    ).json()
    assert t2["completed_at"] is not None

    # Assignments + complete
    a1 = client.post(
        "/api/v1/academics/assignments",
        headers=h_a,
        json={
            "subject_id": subj_id,
            "title": "DP Homework",
            "due_date": (now + timedelta(days=3)).isoformat(),
            "priority": "high",
        },
    ).json()
    a2 = client.post(
        "/api/v1/academics/assignments",
        headers=h_a,
        json={"subject_id": subj_id, "title": "Done HW"},
    ).json()
    done = client.post(f"/api/v1/academics/assignments/{a2['id']}/complete", headers=h_a)
    assert done.status_code == 200 and done.json()["status"] == "completed"
    filtered = client.get(
        f"/api/v1/academics/assignments?subject_id={subj_id}&status=pending", headers=h_a
    ).json()
    assert [x["id"] for x in filtered] == [a1["id"]]

    # Exams
    exam = client.post(
        "/api/v1/academics/exams",
        headers=h_a,
        json={
            "subject_id": subj_id,
            "title": "CS301 Midterm",
            "exam_date": (now + timedelta(days=10)).isoformat(),
            "location": "Room 101",
        },
    )
    assert exam.status_code == 201

    # Attendance calculation: 2 present, 1 absent, 1 excused -> 66.67%
    for offset, st in [(0, "present"), (1, "present"), (2, "absent"), (3, "excused")]:
        r = client.post(
            "/api/v1/academics/attendance",
            headers=h_a,
            json={
                "subject_id": subj_id,
                "attendance_date": (today - timedelta(days=offset)).isoformat(),
                "status": st,
            },
        )
        assert r.status_code == 201
    att_sum = client.get("/api/v1/academics/attendance/summary", headers=h_a).json()
    assert len(att_sum) == 1
    assert att_sum[0]["present"] == 2
    assert att_sum[0]["absent"] == 1
    assert att_sum[0]["excused"] == 1
    assert Decimal(str(att_sum[0]["attendance_percentage"])) == Decimal("66.67")

    # -------------------- KNOWLEDGE --------------------
    note = client.post(
        "/api/v1/knowledge/notes",
        headers=h_a,
        json={
            "subject_id": subj_id,
            "title": "Knapsack Notes",
            "content": "Memoization vs tabulation for knapsack problem",
            "tags": "dp,algorithms",
        },
    ).json()
    assert client.get(f"/api/v1/knowledge/notes/{note['id']}", headers=h_b).status_code == 404

    # File upload + UUID storage + owner-only download + invalid file rejection
    bad_up = client.post(
        "/api/v1/knowledge/resources/upload",
        headers=h_a,
        data={"title": "Bad"},
        files={"file": ("evil.exe", b"mz", "application/octet-stream")},
    )
    assert bad_up.status_code == 400

    up = client.post(
        "/api/v1/knowledge/resources/upload",
        headers=h_a,
        data={"title": "DP Cheat Sheet", "subject_id": str(subj_id)},
        files={"file": ("cheatsheet.txt", b"dp summary bytes", "text/plain")},
    )
    assert up.status_code == 201
    res_id = up.json()["id"]
    stored_files = list(upload_dir.iterdir())
    assert len(stored_files) == 1
    assert stored_files[0].name != "cheatsheet.txt"

    assert client.get(f"/api/v1/knowledge/resources/{res_id}/download", headers=h_b).status_code == 404
    dl = client.get(f"/api/v1/knowledge/resources/{res_id}/download", headers=h_a)
    assert dl.status_code == 200 and dl.content == b"dp summary bytes"

    # Search finds Alice's note, nothing for Bob
    assert len(client.get("/api/v1/knowledge/search?q=knapsack", headers=h_a).json()["notes"]) == 1
    assert len(client.get("/api/v1/knowledge/search?q=knapsack", headers=h_b).json()["notes"]) == 0

    # Delete resource removes DB row and stored file
    assert client.delete(f"/api/v1/knowledge/resources/{res_id}", headers=h_a).status_code == 204
    assert list(upload_dir.iterdir()) == []

    # -------------------- STUDY --------------------
    plan = client.post(
        "/api/v1/study/plans",
        headers=h_a,
        json={
            "subject_id": subj_id,
            "topic_id": t1["id"],
            "title": "Practice DP",
            "scheduled_date": today.isoformat(),
            "planned_minutes": 90,
            "plan_type": "daily",
        },
    ).json()
    sess = client.post(
        "/api/v1/study/sessions",
        headers=h_a,
        json={
            "subject_id": subj_id,
            "topic_id": t1["id"],
            "study_plan_id": plan["id"],
            "started_at": (now - timedelta(minutes=60)).isoformat(),
            "ended_at": now.isoformat(),
            "duration_minutes": 60,
            "focus_rating": 4,
        },
    )
    assert sess.status_code == 201
    weak = client.get("/api/v1/study/weak-topics", headers=h_a).json()
    assert any(w["topic_id"] == t1["id"] for w in weak)
    analytics = client.get("/api/v1/study/analytics", headers=h_a).json()
    assert analytics["total_study_minutes"] == 60
    assert Decimal(str(analytics["total_study_hours"])) == Decimal("1.00")
    assert Decimal(str(analytics["topic_completion_percentage"])) == Decimal("50.00")

    # -------------------- FINANCE (Decimal arithmetic) --------------------
    cat_food = client.post(
        "/api/v1/finance/categories",
        headers=h_a,
        json={"name": "Food", "category_type": "expense"},
    ).json()
    client.post(
        "/api/v1/finance/transactions",
        headers=h_a,
        json={
            "transaction_type": "income",
            "amount": "1000.10",
            "transaction_date": today.isoformat(),
        },
    )
    client.post(
        "/api/v1/finance/transactions",
        headers=h_a,
        json={
            "transaction_type": "pocket_money",
            "amount": "500.20",
            "transaction_date": today.isoformat(),
        },
    )
    client.post(
        "/api/v1/finance/transactions",
        headers=h_a,
        json={
            "category_id": cat_food["id"],
            "transaction_type": "expense",
            "amount": "200.05",
            "transaction_date": today.isoformat(),
        },
    )
    client.post(
        "/api/v1/finance/budgets",
        headers=h_a,
        json={"year": today.year, "month": today.month, "amount_limit": "1000.00"},
    )
    bal = client.get("/api/v1/finance/balance", headers=h_a).json()
    assert Decimal(str(bal["available_balance"])) == Decimal("1300.25")
    assert Decimal(str(client.get("/api/v1/finance/balance", headers=h_b).json()["available_balance"])) == Decimal("0.00")

    fin_sum = client.get(
        f"/api/v1/finance/summary?year={today.year}&month={today.month}", headers=h_a
    ).json()
    assert Decimal(str(fin_sum["budget_utilisation_percentage"])) == Decimal("20.01")
    assert fin_sum["category_breakdown"][0]["category_name"] == "Food"

    # -------------------- DASHBOARD --------------------
    dash = client.get("/api/v1/dashboard/summary", headers=h_a).json()
    assert len(dash["upcoming_assignments"]) == 1
    assert len(dash["upcoming_exams"]) == 1
    assert len(dash["recent_notes"]) == 1
    assert Decimal(str(dash["total_study_hours"])) == Decimal("1.00")
    assert Decimal(str(dash["topic_completion_percentage"])) == Decimal("50.00")
    assert Decimal(str(dash["available_balance"])) == Decimal("1300.25")
    assert Decimal(str(dash["monthly_expenses"])) == Decimal("200.05")

    # Bob's dashboard is completely isolated (empty)
    dash_b = client.get("/api/v1/dashboard/summary", headers=h_b).json()
    assert dash_b["upcoming_assignments"] == []
    assert dash_b["recent_notes"] == []
    assert Decimal(str(dash_b["available_balance"])) == Decimal("0.00")


def test_ai_context_missing_key_success_timeout_and_quota(
    phase_b_client, monkeypatch
) -> None:
    client, _ = phase_b_client
    h_a = _auth_headers(client, "ai_alice")
    h_b = _auth_headers(client, "ai_bob")

    client.post(
        "/api/v1/knowledge/notes",
        headers=h_a,
        json={"title": "Alice Secret Note", "content": "ONLY_ALICE_MARKER"},
    )
    client.post(
        "/api/v1/knowledge/notes",
        headers=h_b,
        json={"title": "Bob Secret Note", "content": "ONLY_BOB_MARKER"},
    )

    # 1. Missing GEMINI_API_KEY -> graceful 503
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    r503 = client.post("/api/v1/ai/chat", headers=h_a, json={"message": "What should I study?"})
    assert r503.status_code == 503

    # 2. Context isolation + successful mocked Gemini call
    from pydantic import SecretStr

    monkeypatch.setattr(settings, "GEMINI_API_KEY", SecretStr("fake-gemini-key-for-testing"))
    captured: dict = {}

    class _MockOkClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers=None, json=None):
            captured["headers"] = headers
            captured["json"] = json
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "Focus on DP!"}]}}]},
            )

    monkeypatch.setattr(ai_service.httpx, "Client", _MockOkClient)
    rok = client.post("/api/v1/ai/chat", headers=h_a, json={"message": "What should I study?"})
    assert rok.status_code == 200
    assert rok.json()["reply"] == "Focus on DP!"
    sys_prompt = captured["json"]["system_instruction"]["parts"][0]["text"]
    assert "ONLY_ALICE_MARKER" in sys_prompt
    assert "ONLY_BOB_MARKER" not in sys_prompt

    # 3. Timeout -> 504
    class _MockTimeoutClient(_MockOkClient):
        def post(self, *args, **kwargs):
            raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(ai_service.httpx, "Client", _MockTimeoutClient)
    assert (
        client.post("/api/v1/ai/chat", headers=h_a, json={"message": "hi"}).status_code == 504
    )

    # 4. Upstream 429 quota -> 429
    class _MockQuotaClient(_MockOkClient):
        def post(self, *args, **kwargs):
            return httpx.Response(429, json={"error": {"message": "quota exceeded"}})

    monkeypatch.setattr(ai_service.httpx, "Client", _MockQuotaClient)
    assert (
        client.post("/api/v1/ai/chat", headers=h_a, json={"message": "hi"}).status_code == 429
    )
