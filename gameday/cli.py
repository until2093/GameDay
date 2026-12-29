from __future__ import annotations

import argparse
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv
from rich.console import Console
from rich.markup import escape

from . import calendar_source, planning, report, sports
from .models import Verdict

PROJECT_DIR = planning.PROJECT_DIR
DEMO_ICS = planning.DEMO_ICS


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="watch.py", description="Find gaps in your calendar to watch sport, live or on replay.")
    p.add_argument("--config", type=Path, default=PROJECT_DIR / "config.toml", help="path to config.toml")
    p.add_argument("--days", type=int, help="how many days ahead to plan (default: days_ahead in config)")
    p.add_argument("--leagues", help="only these leagues, comma-separated, e.g. nba,nbl")
    p.add_argument("--ics", metavar="PATH_OR_URL", help="read busy times from this .ics file or URL")
    p.add_argument("--demo", action="store_true", help="use the sample calendar in examples/")
    p.add_argument("--hide", default="", help="verdicts to hide, e.g. clash,tbd")
    p.add_argument("--export", type=Path, metavar="FILE", help="also save the watch slots to an .ics file")
    p.add_argument("--list-calendars", action="store_true", help="list your iCloud calendars and exit")
    p.add_argument("--list-leagues", action="store_true", help="list every league you can use and exit")
    p.add_argument("--find-league", metavar="NAME", help="search ESPN for a league to add, e.g. --find-league afl")
    return p


def load_config(path: Path) -> dict:
    try:
        return planning.read_config(path)
    except planning.PlanError as exc:
        sys.exit(str(exc))


def parse_hide(text: str) -> set[Verdict]:
    valid = {v.value: v for v in Verdict}
    hide = set()
    for name in (part.strip().lower() for part in text.split(",")):
        if not name:
            continue
        if name not in valid:
            sys.exit(f"--hide: unknown {name!r}. Valid: {', '.join(valid)}")
        hide.add(valid[name])
    return hide


def load_leagues(cfg: dict) -> dict[str, sports.League]:
    try:
        return planning.known_leagues(cfg)
    except planning.PlanError as exc:
        sys.exit(str(exc))


def find_league(query: str, cfg: dict, console: Console) -> int:
    try:
        with console.status(f"Searching ESPN for {query!r}..."):
            matches = sports.find_leagues(query)
    except requests.RequestException as exc:
        console.print(f"[red]Couldn't search ESPN: {exc}[/]")
        return 1
    if not matches:
        console.print(f"[yellow]ESPN has no league matching {query!r}. Try a shorter or different name.[/]")
        return 1
    known = {league.path: key for key, league in load_leagues(cfg).items()}
    console.print(report.search_table(matches, known))
    new = [m for m in matches if m.path not in known]
    if new:
        console.print(f"\nTo add [bold]{new[0].name}[/], paste this at the end of config.toml:\n")
        console.print(sports.config_snippet(new[0]), markup=False, highlight=False)
        console.print(f"\n[dim]Then try it: python watch.py --leagues {new[0].key} --demo[/]")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    load_dotenv(PROJECT_DIR / ".env")
    console = Console()
    cfg = load_config(args.config)

    if args.list_calendars:
        try:
            for name in calendar_source.list_icloud_calendars():
                console.print(f"• {name}")
        except calendar_source.CalendarError as exc:
            console.print(f"[red]{exc}[/]")
            return 1
        return 0

    if args.list_leagues:
        console.print(report.league_table(load_leagues(cfg), cfg.get("leagues", {})))
        console.print("[dim]Turn one on with enabled = true in config.toml, or try it once with --leagues KEY.[/]")
        return 0

    if args.find_league:
        return find_league(args.find_league, cfg, console)

    hide = parse_hide(args.hide)
    chosen = {x.strip().lower() for x in args.leagues.split(",") if x.strip()} if args.leagues else None

    try:
        with console.status("Reading your calendar and fetching games from ESPN..."):
            result = planning.make_plan(cfg, days=args.days, leagues=chosen, demo=args.demo, ics=args.ics)
    except planning.PlanError as exc:
        sys.exit(str(exc))
    except calendar_source.CalendarError as exc:
        console.print(f"[red]{exc}[/]")
        return 1

    console.print(f"[dim]{result.busy_count} calendar events from {escape(result.calendar_label)}[/]")
    if result.calendar_is_sample:
        console.print("[yellow]Note:[/] this is the sample calendar, not yours. Any clashes are example events. See 'Using your own calendar' in the README.")
    for w in result.warnings:
        console.print(f"[yellow]warning:[/] {escape(w)}")
    report.print_report(result.plans, result.tz, result.now, hide, console)

    if args.export:
        n = report.export_ics(result.plans, args.export)
        console.print(f"Saved {n} watch slots to {args.export}. Double-click it to add them to Calendar.")
    return 0
