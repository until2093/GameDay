from __future__ import annotations

import re

from .models import Broadcast, Game


def team_matches(term: str, full_name: str, abbreviation: str) -> bool:
    term = term.strip().lower()
    if not term:
        return False
    if term in (abbreviation.strip().lower(), full_name.strip().lower()):
        return True
    return re.search(rf"(?<!\w){re.escape(term)}(?!\w)", full_name.lower()) is not None


def should_include(game: Game, include: str) -> bool:
    if game.is_favourite or include == "all":
        return True
    if include == "national":
        return game.is_national
    if include == "ranked":
        return game.home_rank is not None or game.away_rank is not None
    if include == "ranked_matchup":
        return game.home_rank is not None and game.away_rank is not None
    return False


def channel_names(broadcasts: list[Broadcast]) -> set[str]:
    return {
        part.strip().lower()
        for b in broadcasts
        for part in b.name.replace(",", "/").split("/")
        if part.strip()
    }


def replay_services_for(game: Game, services: dict[str, list[str]]) -> list[str]:
    names = channel_names(game.broadcasts)
    return [service for service, aliases in services.items() if names & {a.strip().lower() for a in aliases}]


def apply_preferences(game: Game, cfg: dict) -> None:
    game.is_favourite = any(
        team_matches(term, game.home, game.home_abbr) or team_matches(term, game.away, game.away_abbr)
        for term in cfg.get("teams", [])
    )
    assumed = cfg.get("assume_broadcasts", [])
    if not game.broadcasts and assumed:
        game.broadcasts = [Broadcast(name) for name in assumed]
        game.broadcasts_assumed = True
