from datetime import date, datetime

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


# --- Statz NFL (team abbreviations are Statz/ESPN ones, e.g. "HOU", "WSH") ---


class StatzPlayer(BaseModel):
    name: str
    slug: str
    team: str


class GridGame(BaseModel):
    """One column of a team grid: one of the team's games."""

    key: str  # Statz game id
    date: date
    label: str  # "W12", "WC '25", ...
    opponent: str
    home: bool


class GridRow(BaseModel):
    name: str
    slug: str
    values: list[float | None]  # aligned with TeamGrid.games; None = didn't play (or no figure)
    usage: list[int | None]  # the sub-value: attempts, carries or targets; None when the grid has none


class TeamGrid(BaseModel):
    """get_team_game_by_game for one team and one Statz stat, newest game first."""

    team: str
    stat: str  # Statz stat name, e.g. "receiving_yards"
    games: list[GridGame]
    rows: dict[str, GridRow]  # by player slug; a player with no figure in the whole window has no row
    hidden: int  # players with fewer than 5 games for the team, left out by Statz

    @property
    def last_game_key(self) -> str | None:
        return self.games[0].key if self.games else None

    def roster(self) -> list[StatzPlayer]:
        return [StatzPlayer(name=r.name, slug=s, team=self.team) for s, r in self.rows.items()]


class Injury(BaseModel):
    name: str
    slug: str
    team: str
    status: str  # "Out", "Doubtful", "Questionable", "Injured reserve", ... (not listed = healthy)
    reserve: bool  # on a season-long reserve list (IR, PUP, NFI)
    note: str


class TeamLine(BaseModel):
    abbr: str
    name: str  # e.g. "Houston Texans"
    projected_points: float | None
    win_probability: float | None  # percent, 0-100


class Game(BaseModel):
    game_id: int
    week: int
    kickoff: datetime | None  # None once the game is final
    final: bool
    away: TeamLine
    home: TeamLine


class Projection(BaseModel):
    name: str
    slug: str
    team: str
    values: dict[str, float]  # keyed by our stat labels (config.STATS)


# --- matching ---


class Match(BaseModel):
    prop: Prop
    player: StatzPlayer  # team = the Statz roster or search result he was found on
    method: str  # how the name matched: "exact", "alias", "first-name prefix", "other team", "search"
    team_mismatch: bool


class Unmatched(BaseModel):
    prop: Prop
    reason: str
