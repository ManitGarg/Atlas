"""Non-DB unit tests for Phase G.5.1 Study session editing & timezone validation."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.schemas.study import StudySessionCreate, StudySessionUpdate
from app.services import study_service


def test_study_session_schemas_require_timezone_and_normalize_to_utc() -> None:
    naive = datetime(2027, 1, 2, 12, 0, 0)
    with pytest.raises(ValidationError):
        StudySessionCreate(started_at=naive, duration_minutes=60)
    with pytest.raises(ValidationError):
        StudySessionUpdate(started_at=naive)

    ist = timezone(timedelta(hours=5, minutes=30))
    aware_start = datetime(2027, 1, 2, 17, 30, 0, tzinfo=ist)
    payload = StudySessionCreate(started_at=aware_start, duration_minutes=45)
    assert payload.started_at.tzinfo == timezone.utc
    assert payload.started_at.hour == 12 and payload.started_at.minute == 0

    upd = StudySessionUpdate(subject_id=2, topic_id=5, duration_minutes=90, focus_rating=5)
    assert upd.subject_id == 2
    assert upd.topic_id == 5


def test_update_session_preserves_omitted_fields_and_checks_ownership(monkeypatch) -> None:
    orig_start = datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc)
    orig_end = datetime(2027, 1, 1, 11, 0, tzinfo=timezone.utc)
    session = SimpleNamespace(
        id=10,
        user_id=1,
        subject_id=1,
        topic_id=2,
        started_at=orig_start,
        ended_at=orig_end,
        duration_minutes=60,
        focus_rating=3,
        notes="keep me",
    )
    db = MagicMock()
    db.scalar.return_value = session

    owned_topic = SimpleNamespace(id=7, last_studied_at=None)
    subj_spy = MagicMock()
    topic_spy = MagicMock(return_value=owned_topic)
    monkeypatch.setattr(study_service, "ensure_owned_subject", subj_spy)
    monkeypatch.setattr(study_service, "ensure_owned_topic", topic_spy)

    # Partial update: only focus_rating and topic_id
    updated = study_service.update_session(
        db, 1, 10, StudySessionUpdate(topic_id=7, focus_rating=5)
    )
    assert updated.subject_id == 1
    assert updated.notes == "keep me"
    assert updated.duration_minutes == 60
    assert updated.topic_id == 7
    assert updated.focus_rating == 5
    assert owned_topic.last_studied_at == orig_end
    topic_spy.assert_called_once_with(db, 1, 7)
    subj_spy.assert_not_called()

    # Invalid ended_at < started_at rejected with 400
    with pytest.raises(HTTPException) as exc_400:
        study_service.update_session(
            db, 1, 10, StudySessionUpdate(ended_at=orig_start - timedelta(minutes=10))
        )
    assert exc_400.value.status_code == 400

    # Other user cannot update session (404)
    db.scalar.return_value = None
    with pytest.raises(HTTPException) as exc_404:
        study_service.update_session(db, 2, 10, StudySessionUpdate(duration_minutes=30))
    assert exc_404.value.status_code == 404
