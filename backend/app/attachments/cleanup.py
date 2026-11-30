"""Inspect or expire up to 100 abandoned attachment reservations on the private volume."""

import argparse
import asyncio
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import load_settings
from app.core.database import make_engine

from .config import AttachmentSettings
from .service import AttachmentService
from .storage import LocalStorage


async def cleanup(*, apply: bool) -> int:
    settings = AttachmentSettings()
    service = AttachmentService(settings, LocalStorage(settings.root, settings.min_free_bytes))
    engine = make_engine(load_settings())
    try:
        async with AsyncSession(engine) as db, db.begin():
            return await db.run_sync(service.expire, uuid4(), dry_run=not apply)
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Expire eligible reservations.")
    args = parser.parse_args()
    count = asyncio.run(cleanup(apply=args.apply))
    print(f"{'Expired' if args.apply else 'Eligible'} attachment reservations: {count}")


if __name__ == "__main__":
    main()
