"""Storage adapter for Knowledge file uploads (local disk and private Cloudflare R2)."""
import logging
from pathlib import Path
from typing import Protocol

from fastapi import HTTPException, status

from app.core.config import settings

logger = logging.getLogger("atlas.storage")


class StorageBackend(Protocol):
    def put(self, key: str, content: bytes, content_type: str) -> None: ...

    def get(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...


class LocalStorageBackend:
    """Local filesystem storage for development and automated tests."""

    def __init__(self, upload_dir: str | None = None) -> None:
        self._upload_dir = upload_dir or settings.UPLOAD_DIR

    def _root(self) -> Path:
        root = Path(self._upload_dir).resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _safe_path(self, key: str) -> Path:
        root = self._root()
        candidate = (root / key).resolve()
        if not candidate.is_relative_to(root):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid file path",
            )
        return candidate

    def put(self, key: str, content: bytes, content_type: str) -> None:
        dest = self._safe_path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)

    def get(self, key: str) -> bytes:
        path = self._safe_path(key)
        if not path.is_file():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Stored file not found",
            )
        return path.read_bytes()

    def delete(self, key: str) -> None:
        try:
            self._safe_path(key).unlink(missing_ok=True)
        except OSError:
            logger.warning("local_storage_delete_failed")


class R2StorageBackend:
    """Private Cloudflare R2 (S3-compatible) object storage backend."""

    def __init__(self, client=None, bucket_name: str | None = None) -> None:
        self._bucket = (bucket_name or settings.R2_BUCKET_NAME or "").strip()
        self._client = client

    def _get_client(self):
        if self._client is not None:
            return self._client

        import boto3
        from botocore.config import Config

        endpoint = (settings.R2_ENDPOINT_URL or "").strip().rstrip("/")
        if not endpoint:
            account_id = (settings.R2_ACCOUNT_ID or "").strip()
            endpoint = f"https://{account_id}.r2.cloudflarestorage.com"

        access_key = (
            settings.R2_ACCESS_KEY_ID.get_secret_value()
            if settings.R2_ACCESS_KEY_ID is not None
            else ""
        )
        secret_key = (
            settings.R2_SECRET_ACCESS_KEY.get_secret_value()
            if settings.R2_SECRET_ACCESS_KEY is not None
            else ""
        )

        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=settings.R2_REGION,
            config=Config(
                signature_version="s3v4",
                retries={"max_attempts": 2},
                s3={"addressing_style": "path"},
            ),
        )
        return self._client

    def _is_not_found(self, exc: Exception) -> bool:
        response = getattr(exc, "response", None)
        if not isinstance(response, dict):
            return False
        code = str(response.get("Error", {}).get("Code", ""))
        http_status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        return code in {"NoSuchKey", "NotFound", "404"} or http_status == 404

    def _safe_error_meta(self, exc: Exception) -> dict[str, object]:
        response = getattr(exc, "response", None)
        if not isinstance(response, dict):
            return {"error_type": type(exc).__name__}
        return {
            "error_type": type(exc).__name__,
            "error_code": str(response.get("Error", {}).get("Code", "unknown")),
            "http_status": response.get("ResponseMetadata", {}).get("HTTPStatusCode"),
        }

    def put(self, key: str, content: bytes, content_type: str) -> None:
        try:
            self._get_client().put_object(
                Bucket=self._bucket,
                Key=key,
                Body=content,
                ContentType=content_type or "application/octet-stream",
            )
        except Exception as exc:
            meta = self._safe_error_meta(exc)
            logger.exception("r2_storage_put_failed code=%s status=%s", meta.get("error_code"), meta.get("http_status"))
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="File storage service is temporarily unavailable",
            ) from exc

    def get(self, key: str) -> bytes:
        try:
            obj = self._get_client().get_object(Bucket=self._bucket, Key=key)
            body = obj["Body"].read()
            return body
        except Exception as exc:
            if self._is_not_found(exc):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Stored file not found",
                ) from exc
            meta = self._safe_error_meta(exc)
            logger.exception("r2_storage_get_failed code=%s status=%s", meta.get("error_code"), meta.get("http_status"))
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="File storage service is temporarily unavailable",
            ) from exc

    def delete(self, key: str) -> None:
        try:
            self._get_client().delete_object(Bucket=self._bucket, Key=key)
        except Exception:
            logger.warning("r2_storage_delete_failed")


def get_storage_backend() -> StorageBackend:
    """Return the configured storage backend without caching local test overrides."""
    if settings.STORAGE_BACKEND == "r2":
        return R2StorageBackend()
    return LocalStorageBackend(settings.UPLOAD_DIR)
