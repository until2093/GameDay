from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import tempfile
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .filters import apply_preferences, should_include
from .models import Broadcast, Game
from .timeutils import days_covering, parse_utc

BASE_URL = "https://site.api.espn.com/apis/site/v2/sports"
SEARCH_URL = "https://site.web.api.espn.com/apis/common/v3/search"

CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache" / "espn"
CACHE_MAX_AGE = timedelta(minutes=10)
MAX_PARALLEL_REQUESTS = 4
REFUSED_MESSAGE = (
    "ESPN refused requests for {leagues} (403 Forbidden). This usually means ESPN is blocking this computer "
    "for a few minutes after a lot of requests in a short time. Wait a few minutes, then try again. "
    "Answers that already arrived are kept for {minutes} minutes, so trying again won't repeat them."
)

FORMATS = ("teams", "tennis", "events")
EVENT_SPORTS = {"mma", "racing", "golf", "boxing"}

DEFAULT_MINUTES = {
    "basketball": 150,
    "football": 195,
    "soccer": 115,
    "tennis": 150,
    "hockey": 165,
    "baseball": 190,
    "cricket": 210,
    "australian-football": 170,
    "rugby-league": 110,
    "rugby": 110,
    "mma": 300,
    "racing": 120,
    "golf": 300,
}


@dataclass(frozen=True)
class League:
    key: str
    name: str
    path: str
    extra_params: dict = field(default_factory=dict)
    format: str = "teams"
    defaults: dict = field(default_factory=dict)

    @property
    def sport(self) -> str:
        return self.path.split("/")[0]


LEAGUES: dict[str, League] = {
    "nba": League("nba", "NBA", "basketball/nba"),
    "nfl": League("nfl", "NFL", "football/nfl"),
    "cfb": League("cfb", "CFB", "football/college-football", {"groups": "80", "limit": "300"}),
    "ncaab": League("ncaab", "NCAAB", "basketball/mens-college-basketball", {"groups": "50", "limit": "500"}),
    "nbl": League("nbl", "NBL", "basketball/nbl"),
    "epl": League("epl", "EPL", "soccer/eng.1"),
    "laliga": League("laliga", "LaLiga", "soccer/esp.1"),
    "seriea": League("seriea", "Serie A", "soccer/ita.1"),
    "bundesliga": League("bundesliga", "Bundesliga", "soccer/ger.1"),
    "ligue1": League("ligue1", "Ligue 1", "soccer/fra.1"),
    "ucl": League("ucl", "UCL", "soccer/uefa.champions"),
    "mls": League("mls", "MLS", "soccer/usa.1"),
    "aleague": League("aleague", "A-League", "soccer/aus.1"),
    "atp": League("atp", "ATP", "tennis/atp", format="tennis", defaults={"draws": ["mens-singles"]}),
    "wta": League("wta", "WTA", "tennis/wta", format="tennis", defaults={"draws": ["womens-singles"]}),
}


def guess_format(path: str) -> str:
    sport = path.split("/")[0]
    if sport == "tennis":
        return "tennis"
    return "events" if sport in EVENT_SPORTS else "teams"


def league_for(key: str, cfg: dict) -> League | None:
    path = str(cfg.get("espn", "")).strip("/")
    if not path:
        return LEAGUES.get(key)
    fmt = cfg.get("format") or guess_format(path)
    if fmt not in FORMATS:
        raise ValueError(f"leagues.{key}: format must be one of {', '.join(FORMATS)}, not {fmt!r}")
    return League(key, cfg.get("name", key.upper()), path, dict(cfg.get("params", {})), fmt)


def known_leagues(league_settings: dict[str, dict]) -> dict[str, League]:
    leagues = dict(LEAGUES)
    for key, cfg in league_settings.items():
        if cfg.get("espn"):
            leagues[key] = league_for(key, cfg)
    return leagues


def scoreboard_url(league: League) -> str:
    return f"{BASE_URL}/{league.path}/scoreboard"


def fetch_scoreboard(session: requests.Session, league: League, day: date) -> list[dict]:
    params = {"dates": day.strftime("%Y%m%d")} | league.extra_params
    response = session.get(scoreboard_url(league), params=params, timeout=15)
    response.raise_for_status()
    return response.json().get("events", [])


def cache_path(league: League, day: date, cache_dir: Path | None = None) -> Path:
    params = {"dates": day.strftime("%Y%m%d")} | league.extra_params
    url = scoreboard_url(league) + "?" + "&".join(f"{k}={v}" for k, v in sorted(params.items()))
    return (cache_dir or CACHE_DIR) / f"{hashlib.sha1(url.encode()).hexdigest()}.json.gz"


def cached_scoreboard(
    session: requests.Session,
    league: League,
    day: date,
    cache_dir: Path | None = None,
    max_age: timedelta = CACHE_MAX_AGE,
) -> list[dict]:
    path = cache_path(league, day, cache_dir)
    try:
        if time.time() - path.stat().st_mtime < max_age.total_seconds():
            with gzip.open(path, "rt") as f:
                return json.load(f)
    except (OSError, EOFError, ValueError):
        pass

    events = fetch_scoreboard(session, league, day)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "wb") as raw, gzip.open(raw, "wt") as f:
        json.dump(events, f)
    os.replace(tmp, path)
    return events


def prune_cache(cache_dir: Path | None = None, older_than: timedelta = timedelta(days=1)) -> None:
    cutoff = time.time() - older_than.total_seconds()
    for path in (cache_dir or CACHE_DIR).glob("*"):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:
            pass


def parse_broadcasts(competition: dict) -> list[Broadcast]:
    geo = competition.get("geoBroadcasts") or []
    if geo:
        return [
            Broadcast(
                name=item["media"]["shortName"],
                kind=item.get("type", {}).get("shortName", ""),
                market=item.get("market", {}).get("type", ""),
            )
            for item in geo
            if item.get("media", {}).get("shortName")
        ]
    return [Broadcast(name) for item in competition.get("broadcasts", []) for name in item.get("names", [])]


def parse_rank(competitor: dict) -> int | None:
    rank = competitor.get("curatedRank", {}).get("current")
    return rank if isinstance(rank, int) and 1 <= rank <= 25 else None


def parse_event(event: dict, league: League, duration: timedelta) -> Game:
    comp = event["competitions"][0]
    teams = {c["homeAway"]: c for c in comp["competitors"]}
    home, away = teams["home"], teams["away"]
    status = event["status"]["type"]

    return Game(
        league=league.key,
        league_name=league.name,
        event_id=str(event["id"]),
        start=parse_utc(event["date"]),
        duration=duration,
        home=home["team"]["displayName"],
        away=away["team"]["displayName"],
        home_abbr=home["team"].get("abbreviation", ""),
        away_abbr=away["team"].get("abbreviation", ""),
        state=status.get("state", "pre"),
        time_tbd=comp.get("timeValid") is False or "TBD" in status.get("detail", ""),
        broadcasts=parse_broadcasts(comp),
        home_rank=parse_rank(home),
        away_rank=parse_rank(away),
    )


def player_names(competitor: dict) -> tuple[str, str]:
    person = competitor.get("athlete") or competitor.get("roster") or {}
    full = person.get("displayName", "TBD")
    return full, person.get("shortName") or person.get("shortDisplayName") or full


def parse_seed(competitor: dict) -> int | None:
    seed = competitor.get("curatedRank", {}).get("current")
    return seed if isinstance(seed, int) and 1 <= seed <= 32 else None


def seeded(name: str, seed: int | None) -> str:
    return name if seed is None else f"({seed}) {name}"


def parse_tennis(event: dict, league: League, duration: timedelta, cfg: dict) -> list[Game]:
    if cfg.get("majors_only", True) and not event.get("major"):
        return []
    draws = set(cfg.get("draws", ["mens-singles", "womens-singles"]))
    rounds = {r.lower() for r in cfg.get("rounds", [])}
    tournament = event.get("shortName") or event.get("name", "")

    games = []
    for grouping in event.get("groupings", []):
        if grouping.get("grouping", {}).get("slug") not in draws:
            continue
        for comp in grouping.get("competitions", []):
            round_name = comp.get("round", {}).get("displayName", "")
            if rounds and round_name.lower() not in rounds:
                continue
            if round_name.lower().startswith("qualifying") and not cfg.get("qualifying", False):
                continue
            players = sorted(comp.get("competitors", []), key=lambda c: c.get("order", 0))
            if len(players) != 2:
                continue
            (first, first_short), (second, second_short) = (player_names(p) for p in players)
            if {first.lower(), second.lower()} & {"tbd", "bye"}:
                continue
            first_seed, second_seed = parse_seed(players[0]), parse_seed(players[1])
            games.append(
                Game(
                    league=league.key,
                    league_name=league.name,
                    event_id=str(comp["id"]),
                    start=parse_utc(comp["date"]),
                    duration=duration,
                    home=first,
                    away=second,
                    home_abbr=first_short,
                    away_abbr=second_short,
                    state=comp.get("status", {}).get("type", {}).get("state", "pre"),
                    time_tbd=comp.get("timeValid") is False,
                    broadcasts=parse_broadcasts(comp),
                    home_rank=first_seed,
                    away_rank=second_seed,
                    title=f"{seeded(first, first_seed)} v {seeded(second, second_seed)}",
                    detail=f"{tournament} · {round_name}",
                )
            )
    return games


def session_label(comp: dict) -> str:
    kind = comp.get("type", {})
    return kind.get("text") or kind.get("abbreviation") or ""


def parse_card(event: dict, league: League, duration: timedelta, cfg: dict) -> list[Game]:
    name = event.get("name", "")
    short = event.get("shortName") or name
    comps = event.get("competitions") or []
    wanted = {s.lower() for s in cfg.get("sessions", [])}

    def make(comp: dict, event_id: str, title: str, broadcasts: list[Broadcast], state: str) -> Game:
        return Game(
            league=league.key,
            league_name=league.name,
            event_id=event_id,
            start=parse_utc(comp.get("date") or event["date"]),
            duration=duration,
            home=name,
            away="",
            home_abbr=short,
            state=state,
            time_tbd=comp.get("timeValid") is False,
            broadcasts=broadcasts,
            title=title,
        )

    if wanted:
        return [
            make(
                comp,
                str(comp.get("id") or f"{event['id']}-{i}"),
                f"{short}: {session_label(comp)}",
                parse_broadcasts(comp),
                comp.get("status", {}).get("type", {}).get("state", "pre"),
            )
            for i, comp in enumerate(comps)
            if session_label(comp).lower() in wanted
            or comp.get("type", {}).get("abbreviation", "").lower() in wanted
        ]

    first = min(comps, key=lambda c: c.get("date") or event["date"]) if comps else {}
    broadcasts = list(dict.fromkeys(b for comp in comps for b in parse_broadcasts(comp)))
    state = event.get("status", {}).get("type", {}).get("state", "pre")
    return [make(first, str(event["id"]), name, broadcasts, state)]


def parse_events(event: dict, league: League, duration: timedelta, cfg: dict) -> list[Game]:
    if league.format == "tennis":
        return parse_tennis(event, league, duration, cfg)
    if league.format == "events":
        return parse_card(event, league, duration, cfg)
    return [parse_event(event, league, duration)]


def make_session() -> requests.Session:
    session = requests.Session()
    retries = Retry(total=3, backoff_factor=0.5, status_forcelist=[429, 500, 502, 503, 504])
    session.mount("https://", HTTPAdapter(max_retries=retries))
    session.headers["User-Agent"] = "watchplanner/1.0"
    return session


def fetch_many(
    fetch: Callable[..., list[dict]],
    jobs: list[tuple],
    max_workers: int = 8,
) -> tuple[dict[tuple, list[dict]], list[str]]:
    results: dict[tuple, list[dict]] = {}
    warnings: list[str] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(fetch, *job): job for job in jobs}
        for future in as_completed(futures):
            job = futures[future]
            try:
                results[job] = future.result()
            except requests.RequestException as exc:
                warnings.append(f"{' '.join(map(str, job))}: {exc}")
    return results, warnings


def fetch_games(
    league_settings: dict[str, dict],
    start: datetime,
    end: datetime,
    fetch: Callable[[str, date], list[dict]] | None = None,
) -> tuple[list[Game], list[str]]:
    warnings: list[str] = []
    leagues: dict[str, League] = {}
    for key, cfg in league_settings.items():
        if not cfg.get("enabled", True):
            continue
        try:
            league = league_for(key, cfg)
        except ValueError as exc:
            warnings.append(str(exc))
            continue
        if league is None:
            warnings.append(f'{key}: not a built-in league. Add espn = "sport/league" to [leagues.{key}] (try --find-league).')
        else:
            leagues[key] = league

    refused: set[str] = set()
    if fetch is None:
        session = make_session()
        lock = threading.Lock()
        prune_cache()

        def fetch(key: str, day: date) -> list[dict]:
            if key not in refused:
                try:
                    return cached_scoreboard(session, leagues[key], day)
                except requests.HTTPError as exc:
                    if exc.response is None or exc.response.status_code != 403:
                        raise
            with lock:
                refused.add(key)
            return []

    jobs = [(key, day) for key in leagues for day in days_covering(start, end)]
    results, fetch_warnings = fetch_many(fetch, jobs, max_workers=MAX_PARALLEL_REQUESTS)
    warnings += fetch_warnings
    if refused:
        minutes = int(CACHE_MAX_AGE.total_seconds() // 60)
        warnings.append(REFUSED_MESSAGE.format(leagues=", ".join(sorted(refused)), minutes=minutes))

    games: dict[tuple[str, str], Game] = {}
    for (key, day), events in results.items():
        league = leagues[key]
        cfg = league.defaults | league_settings[key]
        minutes = cfg.get("duration_minutes", DEFAULT_MINUTES.get(league.sport, 150))
        duration = timedelta(minutes=minutes)
        for event in events:
            try:
                parsed = parse_events(event, league, duration, cfg)
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                warnings.append(f"{key} {day}: skipped event {event.get('id', '?')} ({type(exc).__name__}: {exc})")
                continue
            for game in parsed:
                if not start <= game.start <= end:
                    continue
                apply_preferences(game, cfg)
                if should_include(game, cfg.get("include", "all")):
                    games[(game.league, game.event_id)] = game

    return sorted(games.values(), key=lambda g: g.start), sorted(warnings)


@dataclass(frozen=True)
class LeagueMatch:
    name: str
    short: str
    sport: str
    slug: str

    @property
    def path(self) -> str:
        return f"{self.sport}/{self.slug}"

    @property
    def format(self) -> str:
        return guess_format(self.path)

    @property
    def key(self) -> str:
        return re.sub(r"[^a-z0-9]+", "_", self.short.lower()).strip("_") or self.slug.replace(".", "_")


def find_leagues(query: str, session: requests.Session | None = None, limit: int = 10) -> list[LeagueMatch]:
    session = session or make_session()
    while True:
        response = session.get(SEARCH_URL, params={"query": query, "type": "league", "limit": limit}, timeout=15)
        if response.status_code == 400 and limit > 1:
            limit //= 2
            continue
        response.raise_for_status()
        break
    matches = []
    for item in response.json().get("items", []):
        slug = item.get("league") or item.get("defaultLeagueSlug")
        if item.get("sport") and slug:
            name = item.get("displayName", slug)
            matches.append(LeagueMatch(name, item.get("abbreviation") or name, item["sport"], slug))
    return matches


def config_snippet(match: LeagueMatch, key: str | None = None) -> str:
    lines = [
        f"[leagues.{key or match.key}]",
        f"espn = {json.dumps(match.path, ensure_ascii=False)}",
        f"name = {json.dumps(match.short, ensure_ascii=False)}",
    ]
    if match.format != "teams":
        lines.append(f'format = "{match.format}"')
    if match.sport == "racing":
        lines.append('sessions = ["Race"]')
    lines += ['include = "all"', f"duration_minutes = {DEFAULT_MINUTES.get(match.sport, 150)}"]
    return "\n".join(lines)
