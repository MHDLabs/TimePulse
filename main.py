"""Bot-Hosting entry point for TimePulse."""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

# Keep the project runnable directly from the Bot-Hosting repository root.
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from timepulse.app import run_application  # noqa: E402


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_application())
