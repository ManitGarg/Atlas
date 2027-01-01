from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.core.config import Settings
from app.core.rate_limit import UpstashRateLimiter, _client_ip
from app.core.storage import LocalStorageBackend, R2StorageBackend


class _FakeClientError(Exception):
    def __init__(self, code: str, http_status: int):
        super().__init__(code)
        self.response = {
            "Error": {"Code": code},
            "ResponseMetadata": {"HTTPStatusCode": http_status},
        }


def test_r2_storage_put_get_delete_and_error_mapping():
    store: dict[str, bytes] = {}
    client = MagicMock()

    def fake_put(Bucket, Key, Body, ContentType):
        store[Key] = Body

    def fake_get(Bucket, Key):
        if Key not in store:
            raise _FakeClientError("NoSuchKey", 404)
        return {"Body": BytesIO(store[Key])}

    def fake_delete(Bucket, Key):
        store.pop(Key, None)

    client.put_object.side_effect = fake_put
    client.get_object.side_effect = fake_get
    client.delete_object.side_effect = fake_delete

    backend = R2StorageBackend(client=client, bucket_name="atlas-private")
    backend.put("knowledge/1/abc.txt", b"hello r2", "text/plain")
    assert backend.get("knowledge/1/abc.txt") == b"hello r2"

    backend.delete("knowledge/1/abc.txt")
    with pytest.raises(HTTPException) as exc_404:
        backend.get("knowledge/1/abc.txt")
    assert exc_404.value.status_code == 404

    client.get_object.side_effect = RuntimeError("internal s3 boom")
    with pytest.raises(HTTPException) as exc_502:
        backend.get("knowledge/1/abc.txt")
    assert exc_502.value.status_code == 502
    assert "boom" not in str(exc_502.value.detail)


def test_local_storage_blocks_path_traversal(tmp_path):
    storage = LocalStorageBackend(upload_dir=str(tmp_path))
    with pytest.raises(HTTPException) as exc:
        storage.put("../escape.txt", b"nope", "text/plain")
    assert exc.value.status_code == 400


def test_config_validates_r2_and_upstash_requirements():
    base = {
        "_env_file": None,
        "DATABASE_URL": "postgresql+psycopg2://u:p@localhost:5432/d",
        "SECRET_KEY": "x" * 40,
    }
    with pytest.raises(ValidationError):
        Settings(**base, STORAGE_BACKEND="r2")

    ok_r2 = Settings(
        **base,
        STORAGE_BACKEND="r2",
        R2_ACCOUNT_ID="acct123",
        R2_BUCKET_NAME="atlas-files",
        R2_ACCESS_KEY_ID="key",
        R2_SECRET_ACCESS_KEY="secret",
    )
    assert ok_r2.STORAGE_BACKEND == "r2"

    with pytest.raises(ValidationError):
        Settings(**base, RATE_LIMIT_BACKEND="upstash", UPSTASH_REDIS_REST_URL="http://bad", UPSTASH_REDIS_REST_TOKEN="tok")

    with pytest.raises(ValidationError):
        Settings(**base, RATE_LIMIT_BACKEND="upstash", UPSTASH_REDIS_REST_URL="https://example.upstash.io")


def test_upstash_rate_limiter_allow_block_and_fail_modes(monkeypatch):
    responses = []

    class FakeClient:
        def __init__(self, timeout):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers, json):
            item = responses.pop(0)
            if isinstance(item, Exception):
                raise item
            status_code, payload = item
            return SimpleNamespace(status_code=status_code, json=lambda: payload)

    monkeypatch.setattr("app.core.rate_limit.httpx.Client", FakeClient)

    limiter = UpstashRateLimiter(
        rest_url="https://example.upstash.io",
        rest_token="test-token",
        timeout_seconds=1.0,
        fail_open=True,
    )

    # First hit: INCR=1, TTL=-1 -> calls EXPIRE
    responses.extend([
        (200, [{"result": 1}, {"result": -1}]),
        (200, [{"result": 1}]),
    ])
    assert limiter.check("login:1.2.3.4:a@b.com", limit=2, window_seconds=60) is None

    # Exceeded: INCR=3, TTL=42 -> Retry-After 42
    responses.append((200, [{"result": 3}, {"result": 42}]))
    assert limiter.check("login:1.2.3.4:a@b.com", limit=2, window_seconds=60) == 42

    # Outage with fail_open=True -> allows request safely
    responses.append(httpx.ConnectError("down"))
    assert limiter.check("login:1.2.3.4:a@b.com", limit=2, window_seconds=60) is None

    # Outage with fail_open=False -> raises 503
    strict = UpstashRateLimiter(
        rest_url="https://example.upstash.io",
        rest_token="test-token",
        timeout_seconds=1.0,
        fail_open=False,
    )
    responses.append(httpx.ConnectError("down"))
    with pytest.raises(HTTPException) as exc_503:
        strict.check("login:1.2.3.4:a@b.com", limit=2, window_seconds=60)
    assert exc_503.value.status_code == 503


def test_client_ip_ignores_untrusted_x_forwarded_for(monkeypatch):
    req = SimpleNamespace(
        client=SimpleNamespace(host="127.0.0.1"),
        headers={"x-forwarded-for": "203.0.113.99, 10.0.0.1"},
    )
    monkeypatch.setattr("app.core.rate_limit.settings.TRUSTED_PROXY_HEADERS", False)
    assert _client_ip(req) == "127.0.0.1"

    monkeypatch.setattr("app.core.rate_limit.settings.TRUSTED_PROXY_HEADERS", True)
    assert _client_ip(req) == "203.0.113.99"
