from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .filters import replay_services_for
from .models import BusyBlock, Game, Plan, TimeSlot, Verdict
from .timeutils import parse_hhmm, round_up


def subtract(slots: list[TimeSlot], cut_start: datetime, cut_end: datetime) -> list[TimeSlot]:
    result = []
    for slot in slots:
        if cut_end <= slot.start or cut_start >= slot.end:
            result.append(slot)
            continue
        if slot.start < cut_start:
            result.append(TimeSlot(slot.start, cut_start))
        if cut_end < slot.end:
            result.append(TimeSlot(cut_end, slot.end))
    return result


def free_slots(windows: list[TimeSlot], busy: list[BusyBlock], buffer: timedelta) -> list[TimeSlot]:
    slots = list(windows)
    for block in busy:
        slots = subtract(slots, block.start - buffer, block.end + buffer)
    return slots


def watch_windows(start: datetime, end: datetime, tz: ZoneInfo, weekday: list[str], weekend: list[str]) -> list[TimeSlot]:
    windows = []
    day = start.astimezone(tz).date() - timedelta(days=1)
    last_day = end.astimezone(tz).date()
    while day <= last_day:
        opens, closes = weekend if day.weekday() >= 5 else weekday
        window_start = datetime.combine(day, parse_hhmm(opens), tzinfo=tz)
        window_end = datetime.combine(day, parse_hhmm(closes), tzinfo=tz)
        if window_end <= window_start:
            window_end += timedelta(days=1)
        window_start, window_end = max(window_start, start), min(window_end, end)
        if window_end > window_start:
            windows.append(TimeSlot(window_start, window_end))
        day += timedelta(days=1)
    return windows


def priority_key(game: Game) -> tuple:
    return (not game.is_favourite, not game.is_national, game.start)


def fits(game: Game, slots: list[TimeSlot]) -> bool:
    return any(slot.start <= game.start and game.end <= slot.end for slot in slots)


def find_replay_slot(slots: list[TimeSlot], earliest: datetime, latest_start: datetime, needed: timedelta) -> TimeSlot | None:
    for slot in sorted(slots, key=lambda s: s.start):
        begin = round_up(max(slot.start, earliest))
        if begin > latest_start:
            break
        if begin + needed <= slot.end:
            return TimeSlot(begin, begin + needed)
    return None


def reason_not_live(game: Game, now: datetime, conflicts: list[BusyBlock], fit_originally: bool) -> str:
    if game.state == "post":
        return "already finished"
    if game.state == "in" or game.start < now:
        return "in progress"
    if conflicts:
        return "clashes with " + ", ".join(sorted({c.title for c in conflicts}))
    if fit_originally:
        return "a higher-priority game has this slot"
    return "outside your watch hours"


def plan_games(
    games: list[Game],
    busy: list[BusyBlock],
    slots: list[TimeSlot],
    now: datetime,
    services: dict[str, list[str]],
    replay_minutes: dict[str, int],
    replay_delay: timedelta,
    max_wait: timedelta,
    buffer: timedelta = timedelta(0),
) -> list[Plan]:
    original_slots = list(slots)
    slots = list(slots)
    plans: list[Plan] = []
    not_live: list[Game] = []

    for game in sorted(games, key=priority_key):
        if game.time_tbd:
            plans.append(Plan(game, Verdict.TBD, note="kick-off time not announced"))
        elif game.state == "pre" and game.start >= now and fits(game, slots):
            services_for_game = tuple(replay_services_for(game, services))
            plans.append(Plan(game, Verdict.LIVE, TimeSlot(game.start, game.end), services_for_game))
            slots = subtract(slots, game.start, game.end)
        else:
            not_live.append(game)

    for game in not_live:
        conflicts = tuple(b for b in busy if b.start - buffer < game.end and game.start < b.end + buffer)
        note = reason_not_live(game, now, list(conflicts), fits(game, original_slots))
        replay_on = tuple(replay_services_for(game, services))
        started = game.state != "pre" or game.start < now

        if not replay_on:
            if not started:
                plans.append(Plan(game, Verdict.CLASH, conflicts=conflicts, note=note))
            continue

        needed = timedelta(minutes=replay_minutes[game.league]) if game.league in replay_minutes else game.duration
        earliest = max(game.end + replay_delay, now)
        slot = find_replay_slot(slots, earliest, game.end + max_wait, needed)
        if slot:
            plans.append(Plan(game, Verdict.REPLAY, slot, replay_on, conflicts, note))
            slots = subtract(slots, slot.start, slot.end)
        else:
            plans.append(Plan(game, Verdict.NO_SLOT, None, replay_on, conflicts, note + "; no free gap for the replay"))

    return sorted(plans, key=lambda p: p.game.start)
