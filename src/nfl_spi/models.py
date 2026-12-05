from datetime import datetime

from pydantic import BaseModel


class Prop(BaseModel):
    """One YES leg: player records at least `line` of `stat` in the game."""

    player_name: str
    team: str  # Statz abbreviation, e.g. "HOU", "WSH"
    opponent: str
    game_id: str  # Polymarket event slug, e.g. "nfl-hou-pit-2026-12-06"
    kickoff: datetime  # UTC
    stat: str  # one of config.STATS
    line: int  # value needed: the player must record >= line
    yes_best_ask: float
    yes_best_bid: float | None  # None when nobody is bidding
    spread: float | None
    market_slug: str
    market_url: str
    rules_text: str
    dnp_rule: str  # "LFMP", or "UNKNOWN" when the rules text doesn't match the known wording


class Skipped(BaseModel):
    """A market (or whole game) that couldn't become a Prop, and why."""

    slug: str
    reason: str
    game_id: str | None = None  # event slug, to group a game's skipped markets in the UI
