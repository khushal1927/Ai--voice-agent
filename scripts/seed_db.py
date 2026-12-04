"""CLI script to seed MongoDB Atlas (or verify local seed) with clinic services and 14-day slots."""

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.core.config import get_settings  # noqa: E402
from app.db.seed import seed_booking_store  # noqa: E402
from app.db.store import create_booking_store  # noqa: E402


async def main() -> None:
    settings = get_settings()
    store = await create_booking_store(settings, allow_memory_fallback=True)
    summary = await seed_booking_store(store)
    print(json.dumps({"store": type(store).__name__, **summary}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
