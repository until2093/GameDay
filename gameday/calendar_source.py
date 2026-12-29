from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import caldav
import icalendar
import recurring_ical_events
import requests
from caldav.lib.error import AuthorizationError, DAVError

from .models import BusyBlock
from .timeutils import to_local

ICLOUD_CALDAV_URL = "https://caldav.icloud.com"


class CalendarError(Exception):
    pass


def event_end(event) -> date | datetime:
    start = event["DTSTART"].dt
    if "DTEND" in event:
        return event["DTEND"].dt
    if "DURATION" in event:
        return start + event["DURATION"].dt
    if isinstance(start, datetime):
        return start
    return start + timedelta(days=1)


def busy_blocks_from_ical(
    cal: icalendar.Calendar,
    start: datetime,
    end: datetime,
    tz: ZoneInfo,
    ignore_all_day: bool = True,
    ignore_free: bool = True,
) -> list[BusyBlock]:
    blocks = []
    for event in recurring_ical_events.of(cal).between(start, end):
        if str(event.get("STATUS", "")).upper() == "CANCELLED":
            continue
        if ignore_free and str(event.get("TRANSP", "")).upper() == "TRANSPARENT":
            continue
        event_start = event["DTSTART"].dt
        if ignore_all_day and not isinstance(event_start, datetime):
            continue
        title = str(event.get("SUMMARY", "")).strip() or "Busy"
        blocks.append(BusyBlock(to_local(event_start, tz), to_local(event_end(event), tz), title))
    return sorted(blocks, key=lambda b: b.start)


def load_ics(source: str, base_dir: Path) -> icalendar.Calendar:
    if source.startswith("webcal://"):
        source = "https://" + source.removeprefix("webcal://")

    if source.startswith(("http://", "https://")):
        try:
            response = requests.get(source, timeout=30)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise CalendarError(f"Couldn't download the calendar from {source}: {exc}") from exc
        data = response.content
    else:
        path = Path(source).expanduser()
        if not path.is_absolute():
            path = base_dir / path
        if not path.exists():
            raise CalendarError(f"Calendar file not found: {path}")
        data = path.read_bytes()

    try:
        return icalendar.Calendar.from_ical(data)
    except ValueError as exc:
        raise CalendarError(f"{source} isn't a valid iCalendar file: {exc}") from exc


def icloud_client() -> caldav.DAVClient:
    username = os.environ.get("ICLOUD_USERNAME", "").strip()
    password = os.environ.get("ICLOUD_APP_PASSWORD", "").strip()
    if not username or not password:
        raise CalendarError(
            "iCloud login missing. Copy .env.example to .env and set ICLOUD_USERNAME "
            "and ICLOUD_APP_PASSWORD (an app-specific password from account.apple.com)."
        )
    return caldav.DAVClient(url=ICLOUD_CALDAV_URL, username=username, password=password)


def load_icloud(
    client,
    start: datetime,
    end: datetime,
    tz: ZoneInfo,
    calendar_names: list[str],
    ignore_all_day: bool = True,
    ignore_free: bool = True,
) -> list[BusyBlock]:
    wanted = {name.strip().lower() for name in calendar_names}
    blocks = []
    for calendar in client.principal().calendars():
        name = (calendar.get_display_name() or "").strip().lower()
        if wanted and name not in wanted:
            continue
        for obj in calendar.search(start=start, end=end, event=True):
            blocks += busy_blocks_from_ical(obj.icalendar_instance, start, end, tz, ignore_all_day, ignore_free)
    return sorted(blocks, key=lambda b: b.start)


def load_busy_blocks(cal_cfg: dict, start: datetime, end: datetime, tz: ZoneInfo, base_dir: Path) -> list[BusyBlock]:
    ignore_all_day = cal_cfg.get("ignore_all_day", True)
    ignore_free = cal_cfg.get("ignore_free", True)

    if cal_cfg.get("source", "icloud") == "ics":
        cal = load_ics(cal_cfg["ics_path"], base_dir)
        return busy_blocks_from_ical(cal, start, end, tz, ignore_all_day, ignore_free)

    try:
        with icloud_client() as client:
            return load_icloud(client, start, end, tz, cal_cfg.get("calendars", []), ignore_all_day, ignore_free)
    except AuthorizationError as exc:
        raise CalendarError("iCloud rejected the login. Check the app-specific password in .env.") from exc
    except DAVError as exc:
        raise CalendarError(f"CalDAV error talking to iCloud: {exc}") from exc


def list_icloud_calendars() -> list[str]:
    try:
        with icloud_client() as client:
            return [c.get_display_name() or "(unnamed)" for c in client.principal().calendars()]
    except AuthorizationError as exc:
        raise CalendarError("iCloud rejected the login. Check the app-specific password in .env.") from exc
    except DAVError as exc:
        raise CalendarError(f"CalDAV error talking to iCloud: {exc}") from exc
