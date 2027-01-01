"""Migration tests executed exclusively against disposable PostgreSQL databases.

Environment variables:
- ATLAS_MIGRATION_ADMIN_URL: Optional admin DB URL (defaults to Settings.DATABASE_URL
  switched to the `postgres` maintenance database). Never connects to `atlas_db`.
- ATLAS_TEST_BACKUP_PATH: Optional path to a PostgreSQL custom-format backup file
  for the backup-restore upgrade rehearsal test.
- ATLAS_TEST_POSTGRES_CONTAINER: Optional Docker container name running PostgreSQL
  used to invoke `pg_restore` when ATLAS_TEST_BACKUP_PATH is set.
"""
import hashlib
import os
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import IntegrityError

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _admin_url() -> URL:
    override = os.environ.get("ATLAS_MIGRATION_ADMIN_URL", "").strip()
    if override:
        url = make_url(override)
    else:
        from app.core.config import settings

        url = make_url(settings.DATABASE_URL)
    return url.set(database="postgres")


def _app_db_name() -> str | None:
    override = os.environ.get("ATLAS_MIGRATION_ADMIN_URL", "").strip()
    if override:
        return None
    from app.core.config import settings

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


def _create_disposable_db(prefix: str) -> tuple[str, str]:
    admin = _admin_url()
    app_db = _app_db_name()
    db_name = f"{prefix}_{uuid.uuid4().hex[:10]}"
    assert db_name.startswith("atlas_mig_")
    assert db_name != "atlas_db" and db_name != app_db
    admin_engine = create_engine(admin, isolation_level="AUTOCOMMIT")
    try:
        with admin_engine.connect() as conn:
            conn.execute(text(f'CREATE DATABASE "{db_name}"'))
    finally:
        admin_engine.dispose()
    return db_name, admin.set(database=db_name).render_as_string(hide_password=False)


def _drop_disposable_db(db_name: str) -> None:
    admin = _admin_url()
    app_db = _app_db_name()
    assert db_name.startswith("atlas_mig_")
    assert db_name != "atlas_db" and db_name != app_db
    admin_engine = create_engine(admin, isolation_level="AUTOCOMMIT")
    try:
        with admin_engine.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :db AND pid <> pg_backend_pid()"
                ),
                {"db": db_name},
            )
            conn.execute(text(f'DROP DATABASE IF EXISTS "{db_name}"'))
    finally:
        admin_engine.dispose()


def _schema_signature(db_url: str) -> dict:
    engine = create_engine(db_url)
    try:
        with engine.connect() as conn:
            insp = inspect(conn)
            sig = {}
            for table in sorted(
                t for t in insp.get_table_names(schema="public") if t != "alembic_version"
            ):
                cols = [
                    (c["name"], str(c["type"]), c["nullable"], c.get("default"))
                    for c in insp.get_columns(table, schema="public")
                ]
                pk = insp.get_pk_constraint(table, schema="public")
                fks = sorted(
                    (
                        fk["name"],
                        tuple(fk["constrained_columns"]),
                        fk["referred_table"],
                        tuple(fk["referred_columns"]),
                        fk.get("options", {}).get("ondelete"),
                    )
                    for fk in insp.get_foreign_keys(table, schema="public")
                )
                uqs = sorted(
                    (uq["name"], tuple(uq["column_names"]))
                    for uq in insp.get_unique_constraints(table, schema="public")
                )
                cks = sorted(
                    ck["name"] for ck in insp.get_check_constraints(table, schema="public")
                )
                idxs = sorted(
                    (idx["name"], idx["unique"], tuple(idx["column_names"]))
                    for idx in insp.get_indexes(table, schema="public")
                )
                sig[table] = {
                    "columns": cols,
                    "pk": (pk.get("name"), tuple(pk.get("constrained_columns", []))),
                    "fks": fks,
                    "uniques": uqs,
                    "checks": cks,
                    "indexes": idxs,
                }
            return sig
    finally:
        engine.dispose()


def test_fresh_install_constraints_trigger_and_rollback() -> None:
    db_name, db_url = _create_disposable_db("atlas_mig_fresh")
    try:
        _run_alembic(db_url, "upgrade", "head")
        _run_alembic(db_url, "check")

        sig = _schema_signature(db_url)
        assert {"users", "refresh_tokens"}.issubset(sig.keys())

        engine = create_engine(db_url)
        try:
            with engine.begin() as conn:
                # Reject unnormalized email
                with pytest.raises(IntegrityError):
                    with conn.begin_nested():
                        conn.execute(
                            text(
                                "INSERT INTO users (full_name, email, hashed_password) "
                                "VALUES ('A', 'Upper@Example.com', 'hash')"
                            )
                        )

                # Valid user insert + updated_at trigger on direct SQL UPDATE
                user_id = conn.execute(
                    text(
                        "INSERT INTO users (full_name, email, hashed_password) "
                        "VALUES ('Alice', 'alice@example.com', 'hash') RETURNING id"
                    )
                ).scalar_one()
                before_ts = conn.execute(
                    text("SELECT updated_at FROM users WHERE id = :id"),
                    {"id": user_id},
                ).scalar_one()
                conn.execute(
                    text("UPDATE users SET updated_at = :old WHERE id = :id"),
                    {"old": before_ts - timedelta(hours=1), "id": user_id},
                )
                after_ts = conn.execute(
                    text("SELECT updated_at FROM users WHERE id = :id"),
                    {"id": user_id},
                ).scalar_one()
                assert after_ts > (before_ts - timedelta(hours=1))

                # Duplicate email rejected by single unique index ix_users_email
                with pytest.raises(IntegrityError):
                    with conn.begin_nested():
                        conn.execute(
                            text(
                                "INSERT INTO users (full_name, email, hashed_password) "
                                "VALUES ('Alice2', 'alice@example.com', 'hash2')"
                            )
                        )

                now = datetime.now(timezone.utc)
                fam = str(uuid.uuid4())

                # Absolute family expiration check: family_expires_at < expires_at rejected
                with pytest.raises(IntegrityError):
                    with conn.begin_nested():
                        conn.execute(
                            text(
                                "INSERT INTO refresh_tokens "
                                "(user_id, family_id, token_hash, issued_at, expires_at, family_expires_at) "
                                "VALUES (:uid, :fid, :h, :iss, :exp, :fexp)"
                            ),
                            {
                                "uid": user_id,
                                "fid": fam,
                                "h": "a" * 64,
                                "iss": now,
                                "exp": now + timedelta(days=7),
                                "fexp": now + timedelta(days=1),
                            },
                        )

                # Valid token pair for self-reference & uniqueness safeguards
                t1_id = conn.execute(
                    text(
                        "INSERT INTO refresh_tokens "
                        "(user_id, family_id, token_hash, issued_at, expires_at, family_expires_at) "
                        "VALUES (:uid, :fid, :h, :iss, :exp, :fexp) RETURNING id"
                    ),
                    {
                        "uid": user_id,
                        "fid": fam,
                        "h": "b" * 64,
                        "iss": now,
                        "exp": now + timedelta(days=7),
                        "fexp": now + timedelta(days=30),
                    },
                ).scalar_one()
                t2_id = conn.execute(
                    text(
                        "INSERT INTO refresh_tokens "
                        "(user_id, family_id, token_hash, parent_token_id, issued_at, expires_at, family_expires_at) "
                        "VALUES (:uid, :fid, :h, :pid, :iss, :exp, :fexp) RETURNING id"
                    ),
                    {
                        "uid": user_id,
                        "fid": fam,
                        "h": "c" * 64,
                        "pid": t1_id,
                        "iss": now,
                        "exp": now + timedelta(days=7),
                        "fexp": now + timedelta(days=30),
                    },
                ).scalar_one()
                t3_id = conn.execute(
                    text(
                        "INSERT INTO refresh_tokens "
                        "(user_id, family_id, token_hash, issued_at, expires_at, family_expires_at) "
                        "VALUES (:uid, :fid, :h, :iss, :exp, :fexp) RETURNING id"
                    ),
                    {
                        "uid": user_id,
                        "fid": fam,
                        "h": "d" * 64,
                        "iss": now,
                        "exp": now + timedelta(days=7),
                        "fexp": now + timedelta(days=30),
                    },
                ).scalar_one()

                # Reject self-reference on parent_token_id
                with pytest.raises(IntegrityError):
                    with conn.begin_nested():
                        conn.execute(
                            text(
                                "UPDATE refresh_tokens SET parent_token_id = id WHERE id = :id"
                            ),
                            {"id": t1_id},
                        )

                # Reject self-reference on replaced_by_token_id
                with pytest.raises(IntegrityError):
                    with conn.begin_nested():
                        conn.execute(
                            text(
                                "UPDATE refresh_tokens SET replaced_by_token_id = id WHERE id = :id"
                            ),
                            {"id": t1_id},
                        )

                # Valid replacement pointer + reject duplicate replaced_by_token_id
                conn.execute(
                    text(
                        "UPDATE refresh_tokens SET replaced_by_token_id = :rep WHERE id = :id"
                    ),
                    {"rep": t2_id, "id": t1_id},
                )
                with pytest.raises(IntegrityError):
                    with conn.begin_nested():
                        conn.execute(
                            text(
                                "UPDATE refresh_tokens SET replaced_by_token_id = :rep WHERE id = :id"
                            ),
                            {"rep": t2_id, "id": t3_id},
                        )

                # Reject duplicate non-NULL parent_token_id (prevents rotation branching)
                with pytest.raises(IntegrityError):
                    with conn.begin_nested():
                        conn.execute(
                            text(
                                "INSERT INTO refresh_tokens "
                                "(user_id, family_id, token_hash, parent_token_id, issued_at, expires_at, family_expires_at) "
                                "VALUES (:uid, :fid, :h, :pid, :iss, :exp, :fexp)"
                            ),
                            {
                                "uid": user_id,
                                "fid": fam,
                                "h": "e" * 64,
                                "pid": t1_id,
                                "iss": now,
                                "exp": now + timedelta(days=7),
                                "fexp": now + timedelta(days=30),
                            },
                        )

                # Multiple NULL values remain allowed in both parent_token_id and replaced_by_token_id
                null_pair_count = conn.execute(
                    text(
                        "SELECT COUNT(*) FROM refresh_tokens "
                        "WHERE parent_token_id IS NULL AND replaced_by_token_id IS NULL"
                    )
                ).scalar_one()
                # t3 already has both NULL; insert one more initial unrotated token
                conn.execute(
                    text(
                        "INSERT INTO refresh_tokens "
                        "(user_id, family_id, token_hash, parent_token_id, replaced_by_token_id, "
                        "issued_at, expires_at, family_expires_at) "
                        "VALUES (:uid, :fid, :h, NULL, NULL, :iss, :exp, :fexp)"
                    ),
                    {
                        "uid": user_id,
                        "fid": str(uuid.uuid4()),
                        "h": "f" * 64,
                        "iss": now,
                        "exp": now + timedelta(days=7),
                        "fexp": now + timedelta(days=30),
                    },
                )
                assert (
                    conn.execute(
                        text(
                            "SELECT COUNT(*) FROM refresh_tokens "
                            "WHERE parent_token_id IS NULL AND replaced_by_token_id IS NULL"
                        )
                    ).scalar_one()
                    == null_pair_count + 1
                )
        finally:
            engine.dispose()

        # Rollback round-trip on disposable fresh DB
        _run_alembic(db_url, "downgrade", "0004_unique_parent_token_id")
        assert set(_schema_signature(db_url).keys()) == {"users", "refresh_tokens"}
        _run_alembic(db_url, "downgrade", "0003_refresh_token_safeguards")
        assert set(_schema_signature(db_url).keys()) == {"users", "refresh_tokens"}
        _run_alembic(db_url, "downgrade", "0002_users_and_refresh_tokens")
        assert set(_schema_signature(db_url).keys()) == {"users", "refresh_tokens"}
        _run_alembic(db_url, "downgrade", "0001_baseline_users")
        assert set(_schema_signature(db_url).keys()) == {"users"}
        _run_alembic(db_url, "downgrade", "base")
        assert _schema_signature(db_url) == {}
        _run_alembic(db_url, "upgrade", "head")
        assert _schema_signature(db_url) == sig
    finally:
        _drop_disposable_db(db_name)


def test_upgrade_from_restored_backup_preserves_user() -> None:
    backup_env = os.environ.get("ATLAS_TEST_BACKUP_PATH", "").strip()
    container = os.environ.get("ATLAS_TEST_POSTGRES_CONTAINER", "").strip()

    if not backup_env:
        pytest.skip("Set ATLAS_TEST_BACKUP_PATH to run backup-restore migration test.")
    if not container:
        pytest.skip(
            "Set ATLAS_TEST_POSTGRES_CONTAINER to run backup-restore migration test."
        )

    backup_path = Path(backup_env)
    if not backup_path.is_file():
        pytest.skip(f"Backup file not found at ATLAS_TEST_BACKUP_PATH: {backup_path}")

    admin = _admin_url()
    db_name, db_url = _create_disposable_db("atlas_mig_upgrade")
    fresh_name, fresh_url = _create_disposable_db("atlas_mig_parity")
    container_dump = f"/tmp/atlas_mig_test_{uuid.uuid4().hex[:10]}.dump"

    try:
        try:
            subprocess.run(
                ["docker", "cp", str(backup_path), f"{container}:{container_dump}"],
                check=True,
            )
            subprocess.run(
                [
                    "docker",
                    "exec",
                    container,
                    "pg_restore",
                    "-U",
                    admin.username or "postgres",
                    "-d",
                    db_name,
                    "--no-owner",
                    "--no-privileges",
                    "--exit-on-error",
                    container_dump,
                ],
                check=True,
            )
        finally:
            subprocess.run(
                ["docker", "exec", container, "rm", "-f", container_dump],
                check=False,
            )

        def row_digest(url: str) -> tuple[int, str, int]:
            eng = create_engine(url)
            try:
                with eng.connect() as conn:
                    rows = conn.execute(
                        text(
                            "SELECT id, full_name, email, hashed_password FROM users ORDER BY id"
                        )
                    ).fetchall()
                    seq = conn.execute(text("SELECT last_value FROM users_id_seq")).scalar_one()
                    h = hashlib.sha256()
                    for r in rows:
                        h.update(repr(tuple(r)).encode("utf-8"))
                    return len(rows), h.hexdigest(), seq
            finally:
                eng.dispose()

        before = row_digest(db_url)

        _run_alembic(db_url, "stamp", "0001_baseline_users")
        _run_alembic(db_url, "upgrade", "head")
        _run_alembic(db_url, "check")

        after = row_digest(db_url)
        assert after == before

        _run_alembic(fresh_url, "upgrade", "head")
        assert _schema_signature(db_url) == _schema_signature(fresh_url)

        _run_alembic(db_url, "downgrade", "0001_baseline_users")
        assert row_digest(db_url) == before
    finally:
        _drop_disposable_db(db_name)
        _drop_disposable_db(fresh_name)
