from __future__ import annotations

import argparse
import re
import sys
import threading
import webbrowser
from collections import Counter
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

import requests
import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import calendar_source, planning, report, settings, sports
from .models import Plan, Verdict

STATIC_DIR = Path(__file__).resolve().parent / "static"
DEFAULT_CONFIG = planning.PROJECT_DIR / "config.toml"

LABELS = {
    Verdict.LIVE: "Live",
    Verdict.REPLAY: "Replay",
    Verdict.NO_SLOT: "No gap",
    Verdict.CLASH: "Clash",
    Verdict.TBD: "TBD",
}

TeamName = Annotated[str, Field(max_length=60)]


class LeagueChange(BaseModel):
    enabled: bool | None = None
    teams: list[TeamName] | None = Field(default=None, max_length=50)
    include: str | None = None


class NewLeague(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    short: str = Field(min_length=1, max_length=40)
    sport: str = Field(pattern=r"^[a-z0-9-]+$", max_length=40)
    slug: str = Field(pattern=r"^[a-z0-9._-]+$", max_length=40)


GameId = Annotated[str, Field(max_length=120)]


class PickedExport(BaseModel):
    days: int | None = Field(default=None, ge=1, le=21)
    demo: bool = False
    ids: list[GameId] = Field(min_length=1, max_length=2000)


class CalendarLink(BaseModel):
    url: str = Field(min_length=8, max_length=2048)

    @field_validator("url")
    @classmethod
    def check_url(cls, value: str) -> str:
        value = value.strip()
        if any(c.isspace() for c in value):
            raise ValueError("The link must not contain spaces.")
        if not re.match(r"^(https?|webcal)://", value, re.IGNORECASE):
            raise ValueError("The link must start with https://, http:// or webcal://.")
        return value


def calendar_status() -> dict:
    url = settings.load_calendar_link(planning.PROJECT_DIR)
    host = urlsplit(url).hostname or "" if url else ""
    return {"linked": bool(url), "host": host}


def listed_at(plan: Plan):
    if plan.verdict == Verdict.REPLAY and plan.watch_slot:
        return plan.watch_slot.start
    return plan.game.start


def plan_row(plan: Plan, result: planning.PlanResult) -> dict:
    game, tz, now = plan.game, result.tz, result.now
    listed = listed_at(plan)
    local = listed.astimezone(tz)
    when = game_time = ""
    if plan.watch_slot and plan.verdict == Verdict.REPLAY:
        when = f"{report.fmt_day(plan.watch_slot.start, tz, now)} {report.fmt_time(plan.watch_slot.start, tz)}"
        game_time = f"{report.fmt_day(game.start, tz, now)} {report.fmt_time(game.start, tz)}"
    return {
        "id": report.plan_id(plan),
        "day": local.date().isoformat(),
        "day_label": report.fmt_date(local.date()),
        "time": "TBD" if game.time_tbd else report.fmt_time(listed, tz),
        "start": game.start.isoformat(),
        "listed_at": listed.isoformat(),
        "game_time": game_time,
        "league": game.league,
        "league_name": game.league_name,
        "matchup": game.matchup,
        "detail": game.detail,
        "favourite": game.is_favourite,
        "channels": report.channels_text(game),
        "verdict": plan.verdict.value,
        "label": LABELS[plan.verdict],
        "when": when,
        "services": list(plan.replay_services),
        "note": plan.note,
    }


def started_row(game, plan: Plan | None, result: planning.PlanResult) -> dict:
    tz, now = result.tz, result.now
    local = game.start.astimezone(tz)
    finished = game.state == "post"
    if plan and plan.verdict == Verdict.REPLAY and plan.watch_slot:
        slot = plan.watch_slot.start
        how = f"Replay {report.fmt_day(slot, tz, now)} {report.fmt_time(slot, tz)} on {', '.join(plan.replay_services)}"
    elif plan and plan.verdict == Verdict.NO_SLOT:
        how = f"On {', '.join(plan.replay_services)}, but no free gap for the replay"
    else:
        how = "No replay on your services"
    return {
        "id": f"{game.league}-{game.event_id}-started",
        "pickable": False,
        "day": local.date().isoformat(),
        "day_label": report.fmt_date(local.date()),
        "time": report.fmt_time(game.start, tz),
        "start": game.start.isoformat(),
        "listed_at": game.start.isoformat(),
        "game_time": "",
        "league": game.league,
        "league_name": game.league_name,
        "matchup": game.matchup,
        "detail": game.detail,
        "favourite": game.is_favourite,
        "channels": report.channels_text(game),
        "verdict": "started",
        "label": "Finished" if finished else "In progress",
        "when": "",
        "how": how,
        "services": [],
        "note": "",
    }


def plan_json(result: planning.PlanResult) -> dict:
    by_game = {(p.game.league, p.game.event_id): p for p in result.plans}
    started = [started_row(g, by_game.get((g.league, g.event_id)), result) for g in result.started]
    shown_started = {(g.league, g.event_id) for g in result.started}
    rows = [
        (listed_at(p), plan_row(p, result)) for p in result.plans
        if not (p.verdict == Verdict.NO_SLOT and (p.game.league, p.game.event_id) in shown_started)
    ]
    rows += [(g.start, row) for g, row in zip(result.started, started)]
    counts = Counter(row["verdict"] for _, row in rows)
    return {
        "generated": result.now.isoformat(),
        "generated_label": report.fmt_time(result.now, result.tz),
        "timezone": str(result.tz),
        "calendar_events": result.busy_count,
        "calendar": {"label": result.calendar_label, "is_sample": result.calendar_is_sample},
        "warnings": result.warnings,
        "verdicts": [{"key": v.value, "label": LABELS[v], "count": counts[v.value]} for v in Verdict]
        + [{"key": "started", "label": "Started today", "count": len(started)}],
        "games": [row for _, row in sorted(rows, key=lambda pair: pair[0])],
    }


def create_app(config_path: Path = DEFAULT_CONFIG) -> FastAPI:
    load_dotenv(planning.PROJECT_DIR / ".env")
    app = FastAPI(title="watchplanner", docs_url="/api/docs", redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def always_revalidate(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-cache"
        return response
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    def config() -> dict:
        try:
            return planning.read_config(config_path)
        except planning.PlanError as exc:
            raise HTTPException(500, str(exc)) from None

    def known(cfg: dict) -> dict[str, sports.League]:
        try:
            return planning.known_leagues(cfg)
        except planning.PlanError as exc:
            raise HTTPException(500, str(exc)) from None

    def run_plan(days: int | None, demo: bool) -> planning.PlanResult:
        try:
            return planning.make_plan(config(), days=days, demo=demo)
        except (planning.PlanError, calendar_source.CalendarError) as exc:
            raise HTTPException(400, str(exc)) from None

    def change_settings(action) -> None:
        try:
            action()
        except settings.SettingsError as exc:
            raise HTTPException(400, str(exc)) from None

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/plan")
    def get_plan(days: int | None = Query(None, ge=1, le=21), demo: bool = False) -> dict:
        return plan_json(run_plan(days, demo))

    @app.get("/api/plan.ics")
    def get_plan_ics(days: int | None = Query(None, ge=1, le=21), demo: bool = False) -> Response:
        data, _ = report.ics_bytes(run_plan(days, demo).plans)
        return Response(
            data,
            media_type="text/calendar",
            headers={"Content-Disposition": 'attachment; filename="watch-plan.ics"'},
        )

    @app.post("/api/plan.ics")
    def export_picked(export: PickedExport) -> Response:
        result = run_plan(export.days, export.demo)
        data, count = report.ics_bytes(result.plans, picked=set(export.ids), tz=result.tz)
        if not count:
            raise HTTPException(409, "None of the ticked games are in the plan any more. Refresh and tick them again.")
        return Response(
            data,
            media_type="text/calendar",
            headers={
                "Content-Disposition": 'attachment; filename="watch-plan.ics"',
                "X-Event-Count": str(count),
            },
        )

    @app.get("/api/leagues")
    def list_leagues() -> list[dict]:
        cfg = config()
        league_cfg = cfg.get("leagues", {})
        return [
            {
                "key": key,
                "name": league.name,
                "path": league.path,
                "format": league.format,
                "enabled": key in league_cfg and league_cfg[key].get("enabled", True),
                "teams": league_cfg.get(key, {}).get("teams", []),
                "include": league_cfg.get(key, {}).get("include", "all"),
                "custom": key not in sports.LEAGUES,
            }
            for key, league in known(cfg).items()
        ]

    @app.patch("/api/leagues/{key}")
    def change_league(key: str, change: LeagueChange) -> dict:
        change_settings(lambda: settings.update_league(config_path, key, **change.model_dump()))
        return {"key": key}

    @app.post("/api/leagues", status_code=201)
    def add_league(new: NewLeague) -> dict:
        match = sports.LeagueMatch(new.name, new.short, new.sport, new.slug)
        keys = set(known(config()))
        added: list[str] = []
        change_settings(lambda: added.append(settings.add_league(config_path, match, keys)))
        return {"key": added[0]}

    @app.delete("/api/leagues/{key}", status_code=204)
    def remove_league(key: str) -> Response:
        change_settings(lambda: settings.remove_league(config_path, key))
        return Response(status_code=204)

    @app.get("/api/calendar")
    def get_calendar() -> dict:
        return calendar_status()

    @app.post("/api/calendar")
    def link_calendar(link: CalendarLink) -> dict:
        try:
            calendar_source.load_ics(link.url, planning.PROJECT_DIR)
        except calendar_source.CalendarError as exc:
            raise HTTPException(400, str(exc)) from None
        settings.save_calendar_link(planning.PROJECT_DIR, link.url)
        return calendar_status()

    @app.delete("/api/calendar")
    def unlink_calendar() -> dict:
        settings.clear_calendar_link(planning.PROJECT_DIR)
        return calendar_status()

    @app.get("/api/search")
    def search(q: str = Query(min_length=2, max_length=60)) -> list[dict]:
        try:
            matches = sports.find_leagues(q)
        except requests.RequestException as exc:
            raise HTTPException(502, f"Couldn't search ESPN: {exc}") from None
        added = {league.path: key for key, league in known(config()).items()}
        return [
            {
                "name": m.name,
                "short": m.short,
                "sport": m.sport,
                "slug": m.slug,
                "path": m.path,
                "format": m.format,
                "added_as": added.get(m.path),
            }
            for m in matches
        ]

    return app


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="serve.py", description="Run watchplanner as a web page on this computer.")
    parser.add_argument("--port", type=int, default=8000, help="port to listen on (default: 8000)")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="path to config.toml")
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    args = parser.parse_args(argv)
    if not args.config.exists():
        sys.exit(f"Config file not found: {args.config}")

    url = f"http://127.0.0.1:{args.port}"
    print(f"watchplanner is running at {url}  (press Ctrl+C to stop)", flush=True)
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    uvicorn.run(create_app(args.config), host="127.0.0.1", port=args.port, log_level="warning")
    return 0
