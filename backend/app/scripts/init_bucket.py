"""Create the object-storage bucket if missing. Run by the `minio-init` compose service."""

from __future__ import annotations

import asyncio

import structlog

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.integrations.storage import S3Storage


async def main(attempts: int = 30) -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.storage_backend != "s3":
        return
    storage = S3Storage(settings)
    for attempt in range(1, attempts + 1):
        try:
            await storage.ensure_bucket()
            structlog.get_logger(__name__).info("bucket_ready", bucket=settings.s3_bucket)
            return
        except Exception:
            if attempt == attempts:
                raise
            await asyncio.sleep(2)


if __name__ == "__main__":
    asyncio.run(main())
