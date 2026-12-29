from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import calendar_source, scheduler, sports
from .models import Plan

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEMO_ICS = PROJECT_DIR / "examples" / "sample_calendar.ics"
CALENDAR_LINK_FILE = "calendar.local.toml"


def linked_calendar() -> str:
    """The secret .ics URL saved from the web page, or '' if none."""
    try:
        with open(PROJECT_DIR / CALENDAR_LINK_FILE, "rb") as f:
            return str(tomllib.load(f).get("ics_url", "")).strip()
    except (OSError, tomllib.TOMLDecodeError):
        return ""


class PlanError(Exception):
    pass


@dataclass
class PlanResult:
    plans: list[Plan]
    warnings: list[str]
    busy_count: int
    tz: ZoneInfo
    now: datetime
    calendar_label: str = ""
    calendar_is_sample: bool = False
    started: list = field(default_factory=list)


def started_today(games: list, now: datetime, tz: ZoneInfo) -> list:
    today = now.astimezone(tz).date()
    return [
        game for game in games
        if not game.time_tbd
        and (game.state != "pre" or game.start < now)
        and (game.state == "in" or game.start.astimezone(tz).date() == today)
    ]


def read_config(path: Path) -> dict:
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except FileNotFoundError:
        raise PlanError(f"Config file not found: {path}") from None
    except tomllib.TOMLDecodeError as exc:
        raise PlanError(f"{path} isn't valid TOML: {exc}") from None


def config_timezone(cfg: dict) -> ZoneInfo:
    try:
        return ZoneInfo(cfg.get("timezone", "UTC"))
    except (ZoneInfoNotFoundError, ValueError):
        raise PlanError(
            f"Unknown timezone {cfg.get('timezone')!r} in config. Use an IANA name like Australia/Melbourne."
        ) from None


def known_leagues(cfg: dict) -> dict[str, sports.League]:
    try:
        return sports.known_leagues(cfg.get("leagues", {}))
    except ValueError as exc:
        raise PlanError(str(exc)) from None


def choose_leagues(cfg: dict, chosen: set[str] | None = None) -> tuple[dict[str, dict], list[str]]:
    all_leagues = cfg.get("leagues", {})
    known = known_leagues(cfg)
    warnings = [
        f'[leagues.{key}] has no espn = "sport/league" line, so it\'s skipped. Try --find-league {key}'
        for key in sorted(set(all_leagues) - set(known))
    ]
    if chosen is None:
        return {k: v for k, v in all_leagues.items() if k in known}, warnings
    unknown = chosen - set(known)
    if unknown:
        raise PlanError(
            f"Unknown league(s): {', '.join(sorted(unknown))}. Choose from: {', '.join(known)}.\n"
            "To add another, search ESPN with: python watch.py --find-league NAME"
        )
    return {k: {**all_leagues.get(k, {}), "enabled": True} for k in chosen}, warnings


def calendar_settings(cfg: dict, demo: bool = False, ics: str | None = None) -> dict:
    cal_cfg = dict(cfg.get("calendar", {}))
    if demo:
        cal_cfg.update(source="ics", ics_path=str(DEMO_ICS))
        return cal_cfg
    if ics:
        path = ics if "://" in ics else str(Path(ics).expanduser().resolve())
        cal_cfg.update(source="ics", ics_path=path)
        return cal_cfg
    linked = linked_calendar()
    if linked:
        cal_cfg.update(source="ics", ics_path=linked)
    return cal_cfg


def describe_calendar(cal_cfg: dict, base_dir: Path = PROJECT_DIR) -> tuple[str, bool]:
    """Return a friendly name for the calendar being read, and whether it's the sample."""
    if cal_cfg.get("source") == "icloud":
        names = [n for n in cal_cfg.get("calendars", []) if n]
        return ("your iCloud calendars (" + ", ".join(names) + ")" if names else "all your iCloud calendars"), False
    path = str(cal_cfg.get("ics_path", "")).strip()
    if not path:
        return "no calendar set in config.toml", False
    if "://" in path:
        host = urlsplit(path).hostname or path
        return f"a linked calendar ({host})", False
    resolved = Path(path) if Path(path).is_absolute() else base_dir / path
    if resolved.resolve() == DEMO_ICS.resolve():
        return "the sample calendar", True
    return Path(path).name, False


def make_plan(
    cfg: dict,
    *,
    days: int | None = None,
    leagues: set[str] | None = None,
    demo: bool = False,
    ics: str | None = None,
    now: datetime | None = None,
) -> PlanResult:
    tz = config_timezone(cfg)
    now = now or datetime.now(tz)
    days = days or cfg.get("days_ahead", 7)

    replay_cfg = cfg.get("replay", {})
    lookback = timedelta(hours=replay_cfg.get("lookback_hours", 24))
    max_wait = timedelta(hours=replay_cfg.get("max_wait_hours", 48))
    replay_delay = timedelta(minutes=replay_cfg.get("available_after_minutes", 30))

    games_from, games_to = now - lookback, now + timedelta(days=days)
    free_to = games_to + max_wait

    league_cfg, warnings = choose_leagues(cfg, leagues)
    cal_cfg = calendar_settings(cfg, demo, ics)
    cal_label, cal_is_sample = describe_calendar(cal_cfg)

    busy = calendar_source.load_busy_blocks(cal_cfg, games_from, free_to, tz, PROJECT_DIR)
    games, fetch_warnings = sports.fetch_games(league_cfg, games_from, games_to)

    window = cfg.get("watch_window", {})
    buffer = timedelta(minutes=cal_cfg.get("buffer_minutes", 15))
    windows = scheduler.watch_windows(
        now, free_to, tz, window.get("weekday", ["06:00", "23:30"]), window.get("weekend", ["07:00", "23:59"])
    )
    slots = scheduler.free_slots(windows, busy, buffer)

    plans = scheduler.plan_games(
        games, busy, slots, now=now,
        services=replay_cfg.get("services", {}),
        replay_minutes={k: v["replay_minutes"] for k, v in league_cfg.items() if "replay_minutes" in v},
        replay_delay=replay_delay, max_wait=max_wait, buffer=buffer,
    )
    return PlanResult(
        plans, warnings + fetch_warnings, len(busy), tz, now, cal_label, cal_is_sample, started_today(games, now, tz)
    )
