"""Phase A tests: CORS, liveness/readiness probes, domain models, and migration 0005.

Never connects to `atlas_db`. Uses disposable PostgreSQL databases only.
"""
import os
import subprocess
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, settings
from app.db.dependencies import get_db
from app.main import app
from app.models import (
    Assignment,
    AttendanceRecord,
    Budget,
    Exam,
    FinanceCategory,
    Note,
    Resource,
    StudyPlan,
    StudySession,
    Subject,
    Topic,
    Transaction,
    User,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent

DOMAIN_TABLES = {
    "subjects",
    "topics",
    "assignments",
    "exams",
    "attendance_records",
    "notes",
    "resources",
    "study_plans",
    "study_sessions",
    "finance_categories",
    "transactions",
    "budgets",
}


def _admin_url() -> URL:
    override = os.environ.get("ATLAS_MIGRATION_ADMIN_URL", "").strip()
    url = make_url(override) if override else make_url(settings.DATABASE_URL)
    return url.set(database="postgres")


def _app_db_name() -> str | None:
    if os.environ.get("ATLAS_MIGRATION_ADMIN_URL", "").strip():
        return None
    return make_url(settings.DATABASE_URL).database


def _run_alembic(db_url: str, *args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["ALEMBIC_DATABASE_URL"] = db_url
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )


@pytest.fixture(scope="module")
def domain_db():
    admin = _admin_url()
    app_db = _app_db_name()
    db_name = f"atlas_phase_a_{uuid.uuid4().hex[:10]}"
    assert db_name.startswith("atlas_phase_a_")
    assert db_name != "atlas_db" and db_name != app_db

    admin_engine = create_engine(admin, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{db_name}"'))
    admin_engine.dispose()

    db_url = admin.set(database=db_name).render_as_string(hide_password=False)
    engine = create_engine(db_url)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    try:
        yield db_url, engine, factory
    finally:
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


# ---------------------------------------------------------------------------
# Stage 4.3: CORS & Health/Readiness
# ---------------------------------------------------------------------------


def test_cors_config_rejects_wildcard_and_invalid_origins() -> None:
    s = Settings(
        _env_file=None,
        DATABASE_URL="postgresql+psycopg2://u:p@localhost/db",
        SECRET_KEY="a" * 32,
        CORS_ORIGINS=["http://localhost:5173/", "https://atlas.example.com"],
    )
    assert s.CORS_ORIGINS == ["http://localhost:5173", "https://atlas.example.com"]

    for bad in (["*"], ["ftp://example.com"], [""]):
        with pytest.raises(ValidationError):
            Settings(
                _env_file=None,
                DATABASE_URL="postgresql+psycopg2://u:p@localhost/db",
                SECRET_KEY="a" * 32,
                CORS_ORIGINS=bad,
            )


def test_cors_headers_and_liveness_readiness_probes(domain_db) -> None:
    db_url, _, factory = domain_db
    _run_alembic(db_url, "upgrade", "head")

    def override_ok_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_ok_db
    try:
        client = TestClient(app)

        # Root metadata (no postgres_version)
        root = client.get("/")
        assert root.status_code == 200
        assert root.json()["status"] == "ok"
        assert "postgres_version" not in root.text

        # Liveness probe
        live = client.get("/health/live")
        assert live.status_code == 200
        assert live.json() == {"status": "alive"}

        # Readiness probe (connected)
        ready = client.get("/health/ready")
        assert ready.status_code == 200
        assert ready.json() == {"status": "ready", "database": "connected"}
        assert "postgres_version" not in ready.text

        # CORS allowed origin preflight
        allowed_origin = settings.CORS_ORIGINS[0]
        pre = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": allowed_origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type,Authorization",
            },
        )
        assert pre.status_code == 200
        assert pre.headers["access-control-allow-origin"] == allowed_origin
        assert pre.headers["access-control-allow-credentials"] == "true"

        # CORS disallowed origin receives no allow header
        disallowed = client.get("/health/live", headers={"Origin": "https://evil.example"})
        assert "access-control-allow-origin" not in disallowed.headers

        # Readiness probe returns 503 safely on DB outage
        class _BrokenSession:
            def execute(self, *args, **kwargs):
                raise OperationalError("SELECT 1", {}, Exception("db down secret"))

        def override_broken_db():
            yield _BrokenSession()

        app.dependency_overrides[get_db] = override_broken_db
        unready = client.get("/health/ready")
        assert unready.status_code == 503
        assert unready.json() == {"status": "unready", "database": "disconnected"}
        assert "db down secret" not in unready.text
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Domain Models, Constraints, Numeric Precision & Migration 0005 Round-Trip
# ---------------------------------------------------------------------------


def test_domain_models_constraints_precision_and_migration_0005(domain_db) -> None:
    db_url, engine, factory = domain_db
    _run_alembic(db_url, "upgrade", "head")
    _run_alembic(db_url, "check")

    with engine.connect() as conn:
        tables = set(inspect(conn).get_table_names(schema="public"))
        assert DOMAIN_TABLES.issubset(tables)
        assert {"users", "refresh_tokens"}.issubset(tables)

    now = datetime.now(timezone.utc)
    today = date.today()

    with factory() as db:
        user = User(
            full_name="Phase A Student",
            email=f"phasea.{uuid.uuid4().hex[:8]}@example.com",
            hashed_password="placeholder-hash-value",
            is_active=True,
        )
        db.add(user)
        db.flush()

        subject = Subject(
            user_id=user.id, name="Linear Algebra", code="MATH201", credits=Decimal("3.5")
        )
        db.add(subject)
        db.flush()

        topic = Topic(
            user_id=user.id,
            subject_id=subject.id,
            title="Eigenvalues",
            status="in_progress",
            confidence_level=3,
        )
        db.add(topic)
        db.flush()

        assignment = Assignment(
            user_id=user.id,
            subject_id=subject.id,
            title="Problem Set 1",
            due_date=now + timedelta(days=5),
            status="pending",
            priority="high",
        )
        exam = Exam(
            user_id=user.id,
            subject_id=subject.id,
            title="Midterm Exam",
            exam_date=now + timedelta(days=14),
        )
        attendance = AttendanceRecord(
            user_id=user.id,
            subject_id=subject.id,
            attendance_date=today,
            status="present",
        )
        note = Note(
            user_id=user.id,
            subject_id=subject.id,
            title="Lecture 1 Notes",
            content="# Matrix Operations",
            tags="math,linear",
            is_pinned=True,
        )
        resource = Resource(
            user_id=user.id,
            subject_id=subject.id,
            title="Syllabus PDF",
            resource_type="file",
            original_filename="syllabus.pdf",
            stored_filename=f"{uuid.uuid4().hex}.pdf",
            mime_type="application/pdf",
            file_size_bytes=2048,
        )
        plan = StudyPlan(
            user_id=user.id,
            subject_id=subject.id,
            topic_id=topic.id,
            title="Review Eigenvalues",
            scheduled_date=today,
            planned_minutes=60,
            plan_type="daily",
            status="planned",
        )
        db.add_all([assignment, exam, attendance, note, resource, plan])
        db.flush()

        session = StudySession(
            user_id=user.id,
            subject_id=subject.id,
            topic_id=topic.id,
            study_plan_id=plan.id,
            started_at=now - timedelta(minutes=45),
            ended_at=now,
            duration_minutes=45,
            focus_rating=4,
        )
        cat_exp = FinanceCategory(
            user_id=user.id, name="Food", category_type="expense", color="#22c55e"
        )
        db.add_all([session, cat_exp])
        db.flush()

        tx = Transaction(
            user_id=user.id,
            category_id=cat_exp.id,
            transaction_type="expense",
            amount=Decimal("123.45"),
            transaction_date=today,
            description="Lunch",
        )
        overall_budget = Budget(
            user_id=user.id,
            category_id=None,
            year=today.year,
            month=today.month,
            amount_limit=Decimal("5000.00"),
        )
        cat_budget = Budget(
            user_id=user.id,
            category_id=cat_exp.id,
            year=today.year,
            month=today.month,
            amount_limit=Decimal("1500.50"),
        )
        db.add_all([tx, overall_budget, cat_budget])
        db.commit()

        # Exact Decimal precision preserved
        assert db.get(Transaction, tx.id).amount == Decimal("123.45")
        assert db.get(Budget, cat_budget.id).amount_limit == Decimal("1500.50")
        assert db.get(Subject, subject.id).credits == Decimal("3.5")

        # Constraint checks (using savepoints)
        bad_cases = [
            ("non_positive_tx", Transaction(user_id=user.id, transaction_type="expense", amount=Decimal("0.00"), transaction_date=today)),
            ("bad_tx_type", Transaction(user_id=user.id, transaction_type="crypto", amount=Decimal("10.00"), transaction_date=today)),
            ("bad_topic_status", Topic(user_id=user.id, subject_id=subject.id, title="X", status="invalid")),
            ("bad_confidence", Topic(user_id=user.id, subject_id=subject.id, title="Y", confidence_level=6)),
            ("dup_attendance", AttendanceRecord(user_id=user.id, subject_id=subject.id, attendance_date=today, status="absent")),
            ("dup_overall_budget", Budget(user_id=user.id, category_id=None, year=today.year, month=today.month, amount_limit=Decimal("100.00"))),
            ("dup_cat_budget", Budget(user_id=user.id, category_id=cat_exp.id, year=today.year, month=today.month, amount_limit=Decimal("100.00"))),
            ("bad_session_range", StudySession(user_id=user.id, started_at=now, ended_at=now - timedelta(minutes=5), duration_minutes=5)),
        ]
        for label, bad_obj in bad_cases:
            with pytest.raises(IntegrityError, match="."):
                with db.begin_nested():
                    db.add(bad_obj)
                    db.flush()

    # Downgrade 0005 -> 0004 drops only domain tables and preserves users/refresh_tokens
    _run_alembic(db_url, "downgrade", "0004_unique_parent_token_id")
    with engine.connect() as conn:
        after_down = set(inspect(conn).get_table_names(schema="public"))
        assert DOMAIN_TABLES.isdisjoint(after_down)
        assert {"users", "refresh_tokens"}.issubset(after_down)
        assert conn.execute(text("SELECT COUNT(*) FROM users")).scalar_one() == 1

    # Re-upgrade cleanly back to head
    _run_alembic(db_url, "upgrade", "head")
    _run_alembic(db_url, "check")
