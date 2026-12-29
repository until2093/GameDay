from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


def parse_utc(text: str) -> datetime:
    dt = datetime.fromisoformat(text)
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def to_local(value: date | datetime, tz: ZoneInfo) -> datetime:
    if isinstance(value, datetime):
        return value.replace(tzinfo=tz) if value.tzinfo is None else value.astimezone(tz)
    return datetime.combine(value, time(0), tzinfo=tz)


def days_covering(start: datetime, end: datetime, pad_days: int = 1) -> list[date]:
    first = start.date() - timedelta(days=pad_days)
    last = end.date() + timedelta(days=pad_days)
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


def parse_hhmm(text: str) -> time:
    hours, minutes = text.strip().split(":")
    return time(int(hours), int(minutes))


def round_up(dt: datetime, minutes: int = 15) -> datetime:
    floored = dt.replace(second=0, microsecond=0) - timedelta(minutes=dt.minute % minutes)
    return floored if floored == dt else floored + timedelta(minutes=minutes)
