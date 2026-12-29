from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum


@dataclass(frozen=True)
class Broadcast:
    name: str
    kind: str = ""
    market: str = ""


@dataclass
class Game:
    league: str
    league_name: str
    event_id: str
    start: datetime
    duration: timedelta
    home: str
    away: str
    home_abbr: str = ""
    away_abbr: str = ""
    state: str = "pre"
    time_tbd: bool = False
    broadcasts: list[Broadcast] = field(default_factory=list)
    home_rank: int | None = None
    away_rank: int | None = None
    broadcasts_assumed: bool = False
    is_favourite: bool = False
    title: str = ""
    detail: str = ""

    @property
    def end(self) -> datetime:
        return self.start + self.duration

    @property
    def matchup(self) -> str:
        if self.title:
            return self.title
        return f"{_ranked(self.away, self.away_rank)} @ {_ranked(self.home, self.home_rank)}"

    @property
    def is_national(self) -> bool:
        return any(b.market.lower() == "national" for b in self.broadcasts)


def _ranked(name: str, rank: int | None) -> str:
    return name if rank is None else f"#{rank} {name}"


@dataclass(frozen=True)
class BusyBlock:
    start: datetime
    end: datetime
    title: str = "Busy"


@dataclass(frozen=True)
class TimeSlot:
    start: datetime
    end: datetime

    @property
    def length(self) -> timedelta:
        return self.end - self.start


class Verdict(Enum):
    LIVE = "live"
    REPLAY = "replay"
    CLASH = "clash"
    NO_SLOT = "no_slot"
    TBD = "tbd"


@dataclass
class Plan:
    game: Game
    verdict: Verdict
    watch_slot: TimeSlot | None = None
    replay_services: tuple[str, ...] = ()
    conflicts: tuple[BusyBlock, ...] = ()
    note: str = ""
