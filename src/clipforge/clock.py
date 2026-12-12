from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
DEFAULT_SLOT = time(18, 30)


def now_ist() -> datetime:
    return datetime.now(IST)


def next_slot(hour: int = 18, minute: int = 30) -> datetime:
    """Next occurrence of the daily slot in IST. If today's slot passed, tomorrow."""
    now = now_ist()
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return target


def next_slot_iso(hour: int = 18, minute: int = 30) -> str:
    return next_slot(hour, minute).isoformat()


def clock_line() -> str:
    now = now_ist()
    utc = now.astimezone(timezone.utc)
    nxt = next_slot()
    return (
        f"{now:%Y-%m-%d %H:%M:%S %Z}  |  "
        f"{utc:%Y-%m-%d %H:%M:%S UTC}  |  "
        f"next slot: {nxt:%Y-%m-%d %H:%M %Z} ({nxt.isoformat()})"
    )


if __name__ == "__main__":
    print(clock_line())
