"""Statz NFL MCP server -> TeamGrid, Injury, Game, Projection. See docs/DATA_SOURCES.md.

Every Statz call lives in this file, so a switch to the nflreadpy fallback only touches it.
Ported from the NBA app's src/spi/sources/statz.py. Usage, one MCP session per refresh:

    async with Statz() as s:
        grids = await s.team_grids({"HOU": {"receiving_yards", "receptions"}}, GridCache())
"""

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable, Iterable
from contextlib import AsyncExitStack
from datetime import date, datetime
from pathlib import Path
from typing import Any, TypeVar

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from nfl_spi import config
from nfl_spi.models import Game, GridGame, GridRow, Injury, Projection, StatzPlayer, TeamGrid, TeamLine
from nfl_spi.stadiums import STADIUMS  # the 32 team codes

T = TypeVar("T")
log = logging.getLogger(__name__)

# Our stat label -> the Statz grid stat(s) that hold its history (SCRIM YDS is summed per game).
GRID_STATS = {
    "PASS YDS": ("passing_yards",), "PASS TD": ("passing_touchdowns",), "COMP": ("completions",),
    "ATT": ("passing_attempts",), "INT": ("interceptions_thrown",), "RUSH YDS": ("rushing_yards",),
    "CAR": ("carries",), "REC YDS": ("receiving_yards",), "REC": ("receptions",),
    "SCRIM YDS": ("rushing_yards", "receiving_yards"), "ANY TD": ("touchdowns",),
}
# Our stat label -> the get_player_projections keys summed for it.
PROJECTION_KEYS = {
    "PASS YDS": ("passing_yards",), "PASS TD": ("passing_touchdowns",), "COMP": ("passing_completions",),
    "ATT": ("passing_attempts",), "INT": ("passing_interceptions",), "RUSH YDS": ("rushing_yards",),
    "CAR": ("rushing_attempts",), "REC YDS": ("receiving_yards",), "REC": ("receptions",),
    "SCRIM YDS": ("rushing_yards", "receiving_yards"), "ANY TD": ("rushing_touchdowns", "receiving_touchdowns"),
}


class StatzError(Exception):
    pass


def _slug(url: str) -> str:
    """https://statz.ai/nfl/players/cj-stroud-57?utm=... -> cj-stroud-57"""
    return url.split("?")[0].split("/players/")[1].split("/")[0]


def _usage(sub: str | None) -> int | None:
    """'42 att' / '7 car' / '8 tgt' -> 42 / 7 / 8."""
    m = re.match(r"\s*(\d+)", sub or "")
    return int(m.group(1)) if m else None


# --- parsers: structured_content -> models (pure, tested with fixtures) ---


def parse_team_grid(sc: dict, team: str, stat: str) -> TeamGrid:
    panel = sc["panels"][0]
    games = [GridGame(key=c["key"], date=date.fromisoformat(c["date"]), label=c["label"], opponent=c["sub"],
                      home=c["venue"] == "H") for c in panel["columns"]]
    rows = {}
    for r in panel["rows"]:
        slug = _slug(r["url"])
        rows[slug] = GridRow(name=r["name"], slug=slug,
                             values=[c["v"] if c else None for c in r["cells"]],
                             usage=[_usage(c["sub"]) if c else None for c in r["cells"]])
    return TeamGrid(team=team, stat=stat, games=games, rows=rows, hidden=(panel.get("hidden") or {}).get("count", 0))


def parse_injuries(sc: dict, team: str) -> list[Injury]:
    return [
        Injury(name=r["name"], slug=r["slug"], team=team, status=r["status"], reserve=p["key"] == "reserve",
               note=r["detail"].split(" · ", 3)[-1] if r["detail"].count(" · ") >= 3 else "")
        for p in sc.get("panels", []) for r in p.get("rows", [])
    ]


def parse_games(sc: dict) -> list[Game]:
    panel = sc["panels"][0]
    week = int(re.search(r"Week (\d+)", panel["title"]).group(1))

    def side(s: dict) -> TeamLine:
        return TeamLine(abbr=s["abbreviation"], name=s["team"], projected_points=s.get("projected_points"),
                        win_probability=s.get("win_probability"))

    return [
        Game(game_id=r["game_id"], week=week,
             kickoff=datetime.fromisoformat(r["kickoff"]) if r.get("kickoff") else None,
             final=r["home"].get("score") is not None, away=side(r["away"]), home=side(r["home"]))
        for r in panel["rows"]
    ]


def parse_projections(sc: dict, team: str, week: int | None = None) -> list[Projection]:
    """Statz only projects its current week. Nothing for a team without a game that week (no panel),
    or when `week` is given and the projections are for another week (subtitle "Week 13, 2026")."""
    projected = re.search(r"Week (\d+)", sc.get("subtitle", ""))
    if not sc.get("panels") or (week is not None and (projected is None or int(projected.group(1)) != week)):
        return []
    out = []
    for r in sc["panels"][0]["rows"]:
        if not r.get("slug"):
            continue  # team defense row
        got = r.get("projected") or {}
        values = {label: round(sum(got.get(k, 0) for k in keys), 1) for label, keys in PROJECTION_KEYS.items()
                  if any(k in got for k in keys)}
        out.append(Projection(name=r["name"], slug=r["slug"], team=team, values=values))
    return out


def parse_search(sc: dict) -> list[StatzPlayer]:
    return [StatzPlayer(name=p["name"], slug=p["slug"], team=p["team"]) for p in sc.get("players", [])]


def rank_with_ties(values: list[float]) -> list[int]:
    """1 + number of strictly lower values (fewer allowed = better): Statz rounds, so equal values share a rank."""
    return [1 + sum(v < x for v in values) for x in values]


def _logo_team(row: dict) -> str:
    """Team code from the ESPN logo URL (.../500/wsh.png -> WSH): the board's codes (Polymarket's, WSH not WAS)."""
    return row["image"].rsplit("/", 1)[-1].split(".")[0].upper()


def _season(sc: dict) -> int | None:
    m = re.search(r"(\d{4}) regular season", sc.get("subtitle", ""))
    return int(m.group(1)) if m else None


def parse_def_ranks(leaders: dict[str, dict], standings: dict, season: int, teams: Iterable[str]) -> dict[str, dict]:
    """{team: {"games": n, "name": full name, <stat>: (rank, value, league avg, tied), ...}} from get_team_stat_leaders per stat (limit 32) and
    get_standings(group=league). Statz falls back to last season before any game is played: then every
    team gets games=0 (too early). Teams not in `teams` (the 32 codes) are logged and dropped."""
    teams = set(teams)
    out: dict[str, dict] = {}
    for r in standings["panels"][0]["rows"]:
        code = _logo_team(r)
        if code not in teams:
            log.error("defense ranks: standings team %r (%s) does not map to a team code", r.get("name"), code)
            continue
        out[code] = {"games": sum(int(x) for x in r["record"].split("-")), "name": r["name"]}
    for stat, sc in leaders.items():
        rows = sc["panels"][0]["rows"]
        stale = _season(sc) != season
        values = [r["value"] for r in rows]
        avg = sum(values) / len(values)  # plain mean of the teams listed (32 with limit=32)
        ranks = rank_with_ties(values)
        for r, rank in zip(rows, ranks):
            code = _logo_team(r)
            if code not in teams:
                log.error("defense ranks: %s team %r (%s) does not map to a team code", stat, r.get("name"), code)
                continue
            d = out.setdefault(code, {"games": 0, "name": r["name"]})
            d[stat] = (rank, r["value"], avg, ranks.count(rank) > 1)
            if stale:
                d["games"] = 0
    return out


# --- on-disk grid cache ---


class GridCache:
    """Raw grid responses on disk, keyed by (team, stat, team's last game id).

    A grid only changes after the team plays, so an entry stays valid until a newer game appears.
    Lives under data/ (gitignored): it holds real Statz data and is never committed.
    """

    def __init__(self, root: Path = config.STATZ_CACHE_DIR):
        self.root = root

    def _path(self, team: str, stat: str, key: str) -> Path:
        return self.root / f"{team}_{stat}_{key}.json"

    def get(self, team: str, stat: str, key: str) -> dict | None:
        p = self._path(team, stat, key)
        return json.loads(p.read_text()) if p.exists() else None

    def put(self, grid_sc: dict, team: str, stat: str, key: str) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self._path(team, stat, key).write_text(json.dumps(grid_sc))


# --- session ---


class Statz:
    """One MCP session. Batch methods return {key: result | error string}; they never raise per item."""

    def __init__(self, url: str = config.STATZ_URL, concurrency: int = config.STATZ_CONCURRENCY):
        self.url = url
        self._sem = asyncio.Semaphore(concurrency)
        self._session: Any = None  # mcp.ClientSession, or a fake in tests

    async def __aenter__(self) -> "Statz":
        self._stack = AsyncExitStack()  # closes session and stream together, in this task, even on errors
        read, write = await self._stack.enter_async_context(streamable_http_client(self.url))
        self._session = await self._stack.enter_async_context(ClientSession(read, write))
        await self._session.initialize()
        return self

    async def __aexit__(self, *exc) -> None:
        await self._stack.__aexit__(*exc)

    async def _call(self, tool: str, args: dict) -> dict:
        async with self._sem:
            res = await self._session.call_tool(tool, args)
        if res.is_error or res.structured_content is None:
            text = " ".join(getattr(c, "text", "") for c in res.content)
            raise StatzError(f"{tool}({args}): {text or 'no structured result'}")
        return res.structured_content

    async def _batch(self, keys: Iterable, fetch: Callable[[Any], Awaitable[T]]) -> dict[Any, T | str]:
        keys = list(dict.fromkeys(keys))  # dedupe, keep order

        async def one(k) -> T | str:
            try:
                return await fetch(k)
            except Exception as e:  # per-item errors are data, not crashes
                return f"{type(e).__name__}: {e}"

        return dict(zip(keys, await asyncio.gather(*(one(k) for k in keys))))

    async def _grid_sc(self, team: str, stat: str) -> dict:
        return await self._call("get_team_game_by_game", {"team": team, "stat": stat, "last": config.GRID_GAMES})

    async def team_grids(self, needs: dict[str, Iterable[str]], cache: GridCache) -> dict[tuple[str, str], TeamGrid | str]:
        """Grids for each team's Statz stats, keyed (team, stat).

        Per team, the first stat is always fetched fresh: its newest column is the team's last game id.
        The team's other stats come from the cache under that id, or are fetched and stored.
        """
        async def for_team(team: str) -> dict[tuple[str, str], TeamGrid | str]:
            stats = sorted(set(needs[team]))
            out: dict[tuple[str, str], TeamGrid | str] = {}
            try:
                first = await self._grid_sc(team, stats[0])
            except Exception as e:
                return {(team, s): f"{type(e).__name__}: {e}" for s in stats}
            probe = parse_team_grid(first, team, stats[0])
            key = probe.last_game_key
            if key:
                cache.put(first, team, stats[0], key)
            out[(team, stats[0])] = probe

            async def other(stat: str) -> TeamGrid:
                sc = cache.get(team, stat, key) if key else None
                if sc is None:
                    sc = await self._grid_sc(team, stat)
                    grid = parse_team_grid(sc, team, stat)
                    if grid.last_game_key:
                        cache.put(sc, team, stat, grid.last_game_key)
                    return grid
                return parse_team_grid(sc, team, stat)

            out |= {(team, s): g for s, g in (await self._batch(stats[1:], other)).items()}
            return out

        results = await asyncio.gather(*(for_team(t) for t in needs if needs[t]))
        return {k: v for r in results for k, v in r.items()}

    async def injuries(self, teams: Iterable[str]) -> dict[str, list[Injury] | str]:
        async def fetch(team: str) -> list[Injury]:
            return parse_injuries(await self._call("get_injuries", {"team": team}), team)
        return await self._batch(teams, fetch)

    async def games(self, week: int | None = None) -> list[Game]:
        """The week's games (default: Statz's upcoming week). Raises: the board needs it whole."""
        return parse_games(await self._call("get_upcoming_games", {} if week is None else {"week": week}))

    async def projections(self, teams: Iterable[str], week: int | None = None) -> dict[str, list[Projection] | str]:
        """Per team: one call returns at most 25 players, enough for one team."""
        async def fetch(team: str) -> list[Projection]:
            return parse_projections(await self._call("get_player_projections", {"team": team, "limit": 25}), team, week)
        return await self._batch(teams, fetch)

    async def def_ranks(self, season: int) -> dict[str, dict]:
        """parse_def_ranks over 4 team-stat rankings + the league standings, 5 calls. Raises on any failure."""
        stats = sorted(set(config.DEF_STATS.values()))
        scs = await asyncio.gather(*(self._call("get_team_stat_leaders", {"stat": s, "limit": 32}) for s in stats),
                                   self._call("get_standings", {"group": "league"}))
        return parse_def_ranks(dict(zip(stats, scs[:-1])), scs[-1], season, STADIUMS)

    async def search(self, names: Iterable[str]) -> dict[str, list[StatzPlayer] | str]:
        async def fetch(name: str) -> list[StatzPlayer]:
            return parse_search(await self._call("search", {"query": name}))
        return await self._batch(names, fetch)
