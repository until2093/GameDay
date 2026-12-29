from __future__ import annotations

import os
import tempfile
from pathlib import Path

import tomlkit

from .planning import CALENDAR_LINK_FILE, linked_calendar
from .sports import LEAGUES, LeagueMatch, config_snippet

INCLUDE_RULES = ("all", "national", "ranked", "ranked_matchup", "favourites")


class SettingsError(Exception):
    pass


def calendar_link_path(project_dir: Path) -> Path:
    return Path(project_dir) / CALENDAR_LINK_FILE


def load_calendar_link(project_dir: Path) -> str:
    return linked_calendar()


def save_calendar_link(project_dir: Path, url: str) -> None:
    doc = tomlkit.document()
    doc.add(tomlkit.comment("Written by GameDay when you link a calendar on the web page."))
    doc.add(tomlkit.comment("This is a secret link, so it is gitignored and never reaches GitHub."))
    doc["ics_url"] = url
    save(calendar_link_path(project_dir), doc)


def clear_calendar_link(project_dir: Path) -> None:
    calendar_link_path(project_dir).unlink(missing_ok=True)


def load(path: Path) -> tomlkit.TOMLDocument:
    return tomlkit.parse(Path(path).read_text())


def save(path: Path, doc: tomlkit.TOMLDocument) -> None:
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".config-", suffix=".toml")
    text = tomlkit.dumps(doc)
    with os.fdopen(fd, "w") as f:
        f.write(text if text.endswith("\n") else text + "\n")
    os.replace(tmp, path)


def leagues_table(doc: tomlkit.TOMLDocument):
    if "leagues" not in doc:
        doc["leagues"] = tomlkit.table(is_super_table=True)
    return doc["leagues"]


def update_league(
    path: Path,
    key: str,
    *,
    enabled: bool | None = None,
    teams: list[str] | None = None,
    include: str | None = None,
) -> None:
    doc = load(path)
    leagues = leagues_table(doc)
    if key not in leagues:
        if key not in LEAGUES:
            raise SettingsError(f"There's no league called {key!r}.")
        leagues[key] = tomlkit.table()
    table = leagues[key]
    if enabled is not None:
        table["enabled"] = enabled
    if teams is not None:
        table["teams"] = [t.strip() for t in teams if t.strip()]
    if include is not None:
        if include not in INCLUDE_RULES:
            raise SettingsError(f"include must be one of {', '.join(INCLUDE_RULES)}.")
        table["include"] = include
    save(path, doc)


def add_league(path: Path, match: LeagueMatch, known_keys: set[str]) -> str:
    key = match.key
    if key in known_keys:
        raise SettingsError(f"{match.name} is already added as {key!r}.")
    doc = load(path)
    new = tomlkit.table()
    new["enabled"] = True
    new["teams"] = []
    for name, value in tomlkit.parse(config_snippet(match, key))["leagues"][key].items():
        new[name] = value
    leagues_table(doc)[key] = new
    save(path, doc)
    return key


def remove_league(path: Path, key: str) -> None:
    if key in LEAGUES:
        raise SettingsError(f"{key!r} is built in. Switch it off instead.")
    doc = load(path)
    leagues = leagues_table(doc)
    if key not in leagues:
        raise SettingsError(f"There's no league called {key!r}.")
    del leagues[key]
    save(path, doc)
