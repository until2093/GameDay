from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta, timezone
from itertools import groupby
from pathlib import Path
from zoneinfo import ZoneInfo

import icalendar
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from .models import Game, Plan, Verdict
from .sports import League, LeagueMatch

STYLE = {
    Verdict.LIVE: ("green", "LIVE"),
    Verdict.REPLAY: ("cyan", "REPLAY"),
    Verdict.NO_SLOT: ("yellow", "NO GAP"),
    Verdict.CLASH: ("red", "CLASH"),
    Verdict.TBD: ("dim", "TBD"),
}


def fmt_time(dt: datetime, tz: ZoneInfo) -> str:
    local = dt.astimezone(tz)
    suffix = "am" if local.hour < 12 else "pm"
    return f"{local.hour % 12 or 12}:{local.minute:02d}{suffix}"


def fmt_date(day: date) -> str:
    return f"{day:%a} {day.day} {day:%b}"


def fmt_day(dt: datetime, tz: ZoneInfo, now: datetime) -> str:
    local = dt.astimezone(tz).date()
    return "today" if local == now.astimezone(tz).date() else fmt_date(local)


def channels_text(game: Game) -> str:
    names = list(dict.fromkeys(b.name for b in game.broadcasts))
    if not names:
        return "-"
    text = ", ".join(names[:3]) + (" …" if len(names) > 3 else "")
    if game.broadcasts_assumed:
        text += " (assumed)"
    return text


def plan_text(plan: Plan, tz: ZoneInfo, now: datetime) -> str:
    style, label = STYLE[plan.verdict]
    detail = ""
    if plan.verdict == Verdict.REPLAY and plan.watch_slot:
        when = f"{fmt_day(plan.watch_slot.start, tz, now)} {fmt_time(plan.watch_slot.start, tz)}"
        detail = f" {when} on {', '.join(plan.replay_services)}"
    elif plan.verdict == Verdict.LIVE and plan.replay_services:
        detail = f" [dim](replay on {', '.join(plan.replay_services)} too)[/dim]"
    return f"[bold {style}]{label}[/]{detail}"


def build_table(plans: list[Plan], tz: ZoneInfo, now: datetime, hide: set[Verdict]) -> Table:
    table = Table(expand=True)
    table.add_column("Start", no_wrap=True)
    table.add_column("League", no_wrap=True)
    table.add_column("Game")
    table.add_column("On")
    table.add_column("Plan")
    table.add_column("Why", style="dim")

    shown = sorted((p for p in plans if p.verdict not in hide), key=lambda p: p.game.start)
    for day, day_plans in groupby(shown, key=lambda p: p.game.start.astimezone(tz).date()):
        table.add_section()
        table.add_row(f"[bold]{fmt_date(day)}[/]")
        for plan in day_plans:
            game = plan.game
            table.add_row(
                "TBD" if game.time_tbd else fmt_time(game.start, tz),
                game.league_name,
                ("★ " if game.is_favourite else "") + escape(game.matchup) + (f"\n[dim]{escape(game.detail)}[/]" if game.detail else ""),
                channels_text(game),
                plan_text(plan, tz, now),
                plan.note,
            )
    return table


def print_report(plans: list[Plan], tz: ZoneInfo, now: datetime, hide: set[Verdict], console: Console | None = None) -> None:
    console = console or Console()
    table = build_table(plans, tz, now, hide)
    if table.row_count:
        console.print(table)
    elif not plans:
        console.print("[yellow]No games to show. Try more leagues or teams in config.toml, or a longer --days.[/]")
    counts = Counter(p.verdict for p in plans)
    hidden = sum(1 for p in plans if p.verdict in hide)
    summary = "  ".join(f"[{STYLE[v][0]}]{STYLE[v][1]}: {counts[v]}[/]" for v in Verdict if counts[v])
    console.print(summary + (f"  [dim]({hidden} hidden)[/]" if hidden else ""))


def plan_id(plan: Plan) -> str:
    return f"{plan.game.league}-{plan.game.event_id}"


def ics_bytes(plans: list[Plan], picked: set[str] | None = None, tz: ZoneInfo | None = None) -> tuple[bytes, int]:
    cal = icalendar.Calendar()
    cal.add("prodid", "-//watchplanner//EN")
    cal.add("version", "2.0")
    stamp = datetime.now(timezone.utc)
    count = 0
    for plan in plans:
        has_slot = plan.verdict in (Verdict.LIVE, Verdict.REPLAY) and plan.watch_slot is not None
        if picked is None:
            if not has_slot:
                continue
        elif plan_id(plan) not in picked:
            continue
        game = plan.game
        event = icalendar.Event()
        event.add("uid", f"watchplanner-{game.league}-{game.event_id}@local")
        event.add("dtstamp", stamp)
        if has_slot:
            how = "live" if plan.verdict == Verdict.LIVE else f"replay on {', '.join(plan.replay_services)}"
            event.add("dtstart", plan.watch_slot.start.astimezone(timezone.utc))
            event.add("dtend", plan.watch_slot.end.astimezone(timezone.utc))
        elif game.time_tbd:
            how = "time TBD"
            day = game.start.astimezone(tz or timezone.utc).date()
            event.add("dtstart", day)
            event.add("dtend", day + timedelta(days=1))
        else:
            how = "live"
            event.add("dtstart", game.start.astimezone(timezone.utc))
            event.add("dtend", game.end.astimezone(timezone.utc))
        who = game.title or f"{game.away_abbr or game.away} @ {game.home_abbr or game.home}"
        event.add("summary", f"{game.league_name}: {who} ({how})")
        note = "" if has_slot or not plan.note else f"Note: {plan.note}"
        event.add("description", "\n".join(filter(None, [game.matchup, game.detail, f"On: {channels_text(game)}", note])))
        event.add("transp", "TRANSPARENT")
        cal.add_component(event)
        count += 1
    return cal.to_ical(), count


def export_ics(plans: list[Plan], path: Path) -> int:
    data, count = ics_bytes(plans)
    Path(path).write_bytes(data)
    return count


def league_table(leagues: dict[str, League], settings: dict[str, dict]) -> Table:
    table = Table(title="Leagues")
    table.add_column("Key", style="bold")
    table.add_column("League")
    table.add_column("ESPN path", style="dim")
    table.add_column("Format")
    table.add_column("On", justify="center")
    for key, league in leagues.items():
        cfg = settings.get(key)
        on = cfg is not None and cfg.get("enabled", True)
        table.add_row(key, league.name, league.path, league.format, "[green]yes[/]" if on else "[dim]no[/]")
    return table


def search_table(matches: list[LeagueMatch], known: dict[str, str]) -> Table:
    table = Table(title="ESPN leagues")
    table.add_column("League")
    table.add_column("Sport")
    table.add_column("ESPN path", style="dim")
    table.add_column("Format")
    table.add_column("Use it")
    for match in matches:
        use = f"[green]--leagues {known[match.path]}[/]" if match.path in known else "[dim]add to config.toml[/]"
        table.add_row(escape(match.name), match.sport, match.path, match.format, use)
    return table
