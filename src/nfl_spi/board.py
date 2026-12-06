"""End to end: Polymarket props + Statz stats -> one row per matched prop. UI-independent.

Ported from the NBA app (src/spi/board.py). NFL changes, decided after measuring the gateway at about
one call per 2 s (CLAUDE.md, SPEC.md "Pipeline"):
- build_board() returns at once; a background loader fetches one game at a time, in kickoff order,
  and each game joins the board as soon as it's done (progressive load).
- Legs are scored at the event's best ask. Order books are read only for legs that pass the filters
  (strongest first, in the background) and for the leg the user opens; a leg with a book is
  re-priced at its fill for the stake (price_source "book"), the rest keep "event".
"""

import asyncio
import logging
import threading
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx
import pandas as pd

from nfl_spi import config
from nfl_spi.analytics import fill_for_stake, history, prop_metrics, season_of
from nfl_spi.filters import ET
from nfl_spi.matching import match_props, needs_search, rosters_from_grids
from nfl_spi.models import Game, Injury, Match, Projection, Skipped, TeamGrid, Unmatched
from nfl_spi.sources.polymarket_us import GATEWAY, fetch_book, fetch_props, list_events, team_abbr
from nfl_spi.sources.statz_nfl import GRID_STATS, GridCache, Statz

log = logging.getLogger("nfl_spi.board")


@dataclass
class Board:
    week: int | None
    fetched_at: datetime
    sources: dict[str, str | None] = field(default_factory=lambda: {"Polymarket": None, "Statz": None})
    games: list[Game] | None = None  # Statz games of the week (win probabilities); None until known / if failed
    game_status: dict[str, str] = field(default_factory=dict)  # event slug -> queued / loading / loaded / error: ...
    event_games: dict[str, tuple[str, str, datetime]] = field(default_factory=dict)  # slug -> (away, home, kickoff)
    prop_count: int = 0
    skipped: list[Skipped] = field(default_factory=list)
    unmatched: list[Unmatched] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)  # per-item Statz failures: "what" -> error
    matches: list[Match] = field(default_factory=list)
    grids: dict[str, dict[str, TeamGrid]] = field(default_factory=lambda: defaultdict(dict))  # team -> stat -> grid
    injuries: dict[str, list[Injury]] = field(default_factory=dict)
    projections: dict[str, list[Projection]] = field(default_factory=dict)
    books: dict[str, dict | str] = field(default_factory=dict)  # market slug -> order book or error, this refresh only
    done: bool = False  # the loader has finished (every game loaded or failed)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    # background pricing (one worker per refresh): queue of slugs to read, best legs first
    _queue: list[str] = field(default_factory=list, repr=False)
    _cv: threading.Condition = field(default_factory=threading.Condition, repr=False)
    _worker: threading.Thread | None = field(default=None, repr=False)
    _last_poll: float = field(default=0.0, repr=False)
    _stopped: bool = field(default=False, repr=False)  # a newer refresh took over: load and price no more

    def score(self, *, k: float = config.PRIOR_WEIGHT, m: float = config.PRIOR_MEAN,
              theta: float = config.FEE_TIERS[config.FEE_TIER], near_miss: dict[str, int] = config.NEAR_MISS) -> pd.DataFrame:
        """Every matched leg loaded so far, scored at the event's best ask."""
        with self._lock:
            matches, grids = list(self.matches), {t: dict(g) for t, g in self.grids.items()}
            injuries, projections = dict(self.injuries), dict(self.projections)
        return board_rows(matches, grids, injuries, projections, k=k, m=m, theta=theta, near_miss=near_miss)

    def price(self, slugs, wait: float = 0.0) -> None:
        """Queue order books to read in the background, in the given order (pass legs best-first), then wait
        up to `wait` seconds for them. Each call also marks the refresh as watched; a refresh nobody polls
        stops pricing (PRICING_ABANDON)."""
        slugs = list(dict.fromkeys(slugs))
        with self._cv:
            self._last_poll = time.monotonic()
            if self._stopped:
                return
            for s in slugs:
                if s not in self.books and s not in self._queue:
                    self._queue.append(s)
            if self._queue and not (self._worker and self._worker.is_alive()):
                log.info("pricing %d legs (%d books to read)", len(slugs), len(self._queue))
                self._worker = threading.Thread(target=self._price_loop, daemon=True, name="pricing")
                self._worker.start()
            if wait:
                self._cv.wait_for(lambda: all(s in self.books for s in slugs), timeout=wait)

    def stop(self) -> None:
        """A newer refresh took over (they share the gateway's rate limit): load no more games and read
        no more order books. A game or book request already in flight still finishes."""
        with self._cv:
            self._stopped = True
            if self._queue:
                log.info("pricing stopped: a newer refresh started (%d books left)", len(self._queue))
            self._queue.clear()
            self._cv.notify_all()

    @property
    def pricing_pending(self) -> int:
        with self._cv:
            return len(self._queue)

    def _price_loop(self) -> None:
        start = time.monotonic()
        while True:
            with self._cv:
                if not self._queue:
                    log.info("pricing done in %.1fs", time.monotonic() - start)
                    return
                if time.monotonic() - self._last_poll > config.PRICING_ABANDON:
                    log.info("pricing stopped: nobody is watching this refresh (%d books left)", len(self._queue))
                    self._queue.clear()
                    return
                if time.monotonic() - start > config.PRICING_DEADLINE:
                    log.info("pricing deadline: %d legs keep the event price", len(self._queue))
                    self._queue.clear()
                    self._cv.notify_all()
                    return
                slug = self._queue[0]
            try:
                book: dict | str = fetch_book(slug)
            except Exception as e:  # timeout, retries used up, bad payload: the leg keeps the event price
                book = _err_text(e)
                log.warning("book %s failed: %s", slug, book)
            with self._cv:
                self.books[slug] = book
                if slug in self._queue:
                    self._queue.remove(slug)
                self._cv.notify_all()

    def ensure_book(self, slug: str) -> None:
        """Read one leg's order book now (the leg the user opened), unless this refresh already has it."""
        if slug not in self.books:
            try:
                self.books[slug] = fetch_book(slug)
            except Exception as e:
                self.books[slug] = _err_text(e)


def _previous_game(grids: dict[str, TeamGrid]):
    g = next(iter(grids.values()), None)
    return g.games[0].date if g and g.games else None


def board_rows(matches: list[Match], grids: dict[str, dict[str, TeamGrid]], injuries: dict[str, list[Injury]],
               projections: dict[str, list[Projection]], *, k: float, m: float, theta: float,
               near_miss: dict[str, int] = config.NEAR_MISS) -> pd.DataFrame:
    """Pure: one row per match, scored at the event's best ask. Every row has an injury status
    ("Healthy" when not listed): the injury column is always shown, whatever the filters."""
    inj = {i.slug: i for team in injuries.values() for i in team}
    proj = {p.slug: p for team in projections.values() for p in team}
    rows = []
    for mt in matches:
        p, slug = mt.prop, mt.player.slug
        team_grids = grids.get(mt.player.team, {})
        games, window = history(team_grids, slug, p.stat)
        projected = proj[slug].values.get(p.stat) if slug in proj else None
        injury = inj.get(slug)
        rows.append({
            "player": p.player_name, "team": p.team, "opponent": p.opponent, "kickoff": p.kickoff,
            "date": p.kickoff.astimezone(ET).date().isoformat(), "game_id": p.game_id,
            "stat": p.stat, "line": p.line, "ask": p.yes_best_ask, "bid": p.yes_best_bid, "spread": p.spread,
            **prop_metrics(games, window, p.line, p.yes_best_ask, p.stat, season_of(p.kickoff.astimezone(ET).date()),
                           k=k, m=m, theta=theta, near_miss=near_miss, usage_recent=config.USAGE_RECENT),
            "recent": [g.value for g in games], "recent_seasons": [g.season for g in games],
            "recent_dates": [g.date for g in games], "recent_usage": [g.usage for g in games],
            "previous_game": _previous_game(team_grids),
            "injury": injury.status if injury else "Healthy",
            "injury_reserve": injury.reserve if injury else False,
            "injury_note": injury.note if injury else "",
            "projection": projected,
            "proj_margin": projected - p.line if projected is not None else None,
            "team_mismatch": mt.team_mismatch, "statz_team": mt.player.team, "match_method": mt.method,
            "dnp_rule": p.dnp_rule, "market_url": p.market_url, "market_slug": p.market_slug,
            "statz_slug": slug, "rules_text": p.rules_text,
        })
    df = pd.DataFrame(rows)
    return df.sort_values("edge_adj", ascending=False, ignore_index=True) if len(df) else df


def filter_and_rank(df: pd.DataFrame, *, min_streak: int, min_season: int, max_price: float, stats,
                    date: str | None, rank_by: str) -> pd.DataFrame:
    """Pure: always-on filters (max price on the ask alone) and the stat / game-day selection (New York
    date; None = every day), ranked by
    `rank_by`, Out players last."""
    if not len(df):
        return df
    f = df[(df.streak >= min_streak) & (df.streak_season >= min_season) & (df.ask <= max_price)
           & df.stat.isin(stats) & (df.date == date if date else True)]
    return (f.assign(_out=f.injury.eq("Out")).sort_values(["_out", rank_by], ascending=[True, False])
             .drop(columns="_out").reset_index(drop=True))


def with_fills(df: pd.DataFrame, books: dict[str, dict | str], *, stake: float, theta: float, rank_by: str) -> pd.DataFrame:
    """Pure: re-price each leg whose order book has been read at its average fill for `stake` dollars.

    `ask` stays the event's best ask. price_source = "book" for a read book (fee, cost and both edges
    move to the fill), "event" otherwise (event best ask; book_error says why if the read failed). A book
    worth less than the stake is "thin" (priced at what it fills); a book with no asks leaves the leg
    unpriced, ranked last. Ranks on the best price known for each leg; Out players last.
    """
    if not len(df):
        return df
    rows = []
    for _, r in df.iterrows():
        r = r.copy()
        book = books.get(r.market_slug)
        r["price_source"], r["fill_price"], r["fill_contracts"], r["fillable"] = "event", None, None, None
        r["thin"], r["book_error"], r["unpriced"] = False, None, False
        extra = ""
        if isinstance(book, str):
            r["book_error"] = book
        elif isinstance(book, dict):
            r["price_source"] = "book"
            f = fill_for_stake(book["asks"], stake, theta)
            r["thin"], r["fillable"] = not f["filled"], f["spent"]
            if f["avg_price"] is None:
                r["fee"] = r["cost"] = r["edge_raw"] = r["edge_adj"] = None
                r["unpriced"] = True
                extra = "thin: no asks"
            else:
                r["fill_price"], r["fill_contracts"] = f["avg_price"], f["contracts"]
                r["fee"] = f["fee_per_contract"]
                r["cost"] = f["avg_price"] + f["fee_per_contract"]
                r["edge_raw"] = None if pd.isna(r["p_raw"]) else r["p_raw"] - r["cost"]
                r["edge_adj"] = None if pd.isna(r["p_adj"]) else r["p_adj"] - r["cost"]
                if r["thin"]:
                    extra = f"thin: ${f['spent']:.2f} of ${stake:.0f}"
        r["flag_text"] = ", ".join(x for x in (r.get("flag_text") or "", extra) if x)
        rows.append(r)
    out = pd.DataFrame(rows)
    out[rank_by] = pd.to_numeric(out[rank_by])
    out = out.assign(_out=out.injury.eq("Out"))
    return (out.sort_values(["_out", "unpriced", rank_by], ascending=[True, True, False], na_position="last")
               .drop(columns="_out").reset_index(drop=True))


def skipped_summary(skipped: list[Skipped]) -> list[str]:
    """Pure: one line per game for 'game already started', one line per other skipped market."""
    started = Counter(s.game_id for s in skipped if s.reason.startswith("game already started"))
    return ([f"{game}: {n} markets, game already started" for game, n in started.items()]
            + [f"{s.slug}: {s.reason}" for s in skipped if not s.reason.startswith("game already started")])


def _err_text(e: BaseException) -> str:
    while isinstance(e, BaseExceptionGroup) and len(e.exceptions) == 1:  # anyio wraps errors in groups
        e = e.exceptions[0]
    return f"{type(e).__name__}: {e}"


def week_events(events: list[dict], games: list[Game], now: datetime) -> dict[str, tuple[str, str, datetime]]:
    """Polymarket events for the week's games not yet kicked off, by slug, in kickoff order.
    An event matches a Statz game on its two teams and New York kickoff date."""
    by_teams = {frozenset((g.away.abbr, g.home.abbr)): g for g in games if g.kickoff and g.kickoff > now}
    out = {}
    for e in events:
        teams = frozenset(team_abbr(t["abbreviation"]) for t in e.get("teams", []))
        g = by_teams.get(teams)
        start = datetime.fromisoformat(e["startTime"])
        if g and start.astimezone(ET).date() == g.kickoff.astimezone(ET).date():
            out[e["slug"]] = (g.away.abbr, g.home.abbr, g.kickoff)
    return dict(sorted(out.items(), key=lambda kv: kv[1][2]))


async def _load(b: Board, week: int | None, cache: GridCache, now: datetime) -> None:
    """Fill the board one game at a time. Never raises: failures go to sources / game_status / errors."""
    try:
        async with Statz() as s:
            try:
                games = await s.games(week)
            except Exception as e:
                b.sources["Statz"] = _err_text(e)
                return
            b.games, b.week = games, games[0].week if games else week
            try:
                with httpx.Client(base_url=GATEWAY, timeout=30) as c:
                    events = await asyncio.to_thread(list_events, c)
            except Exception as e:
                b.sources["Polymarket"] = _err_text(e)
                return
            b.event_games = week_events(events, games, now)
            b.game_status = {slug: "queued" for slug in b.event_games}
            teams = sorted({t for a, h, _ in b.event_games.values() for t in (a, h)})
            injuries, projections = await s.injuries(teams), await s.projections(teams, b.week)
            with b._lock:
                b.injuries = {t: v for t, v in injuries.items() if not isinstance(v, str)}
                b.projections = {t: v for t, v in projections.items() if not isinstance(v, str)}
                b.errors |= {f"injuries {t}": v for t, v in injuries.items() if isinstance(v, str)}
                b.errors |= {f"projections {t}": v for t, v in projections.items() if isinstance(v, str)}
            for slug in b.event_games:
                if b._stopped:  # a newer refresh took over: the rest of this week isn't loaded
                    b.game_status[slug] = "stopped (newer refresh)"
                    continue
                b.game_status[slug] = "loading"
                try:
                    await _load_game(b, s, slug, cache, now)
                    b.game_status[slug] = "loaded"
                except Exception as e:
                    b.game_status[slug] = f"error: {_err_text(e)}"
    except BaseException as e:  # the Statz connection itself failed (arrives as an ExceptionGroup)
        if isinstance(e, (KeyboardInterrupt, SystemExit)):
            raise
        b.sources["Statz"] = _err_text(e)
    finally:
        b.done = True


async def _load_game(b: Board, s: Statz, slug: str, cache: GridCache, now: datetime) -> None:
    props, skipped = await asyncio.to_thread(fetch_props, [slug], None, now)
    needs: dict[str, set[str]] = defaultdict(set)
    for p in props:
        needs[p.team].update(GRID_STATS[p.stat])
    grids = await s.team_grids(needs, cache)
    with b._lock:
        for (team, stat), g in grids.items():
            if isinstance(g, str):
                b.errors[f"grid {team} {stat}"] = g
            else:
                b.grids[team][stat] = g
        all_grids = [g for t in b.grids.values() for g in t.values()]
    rosters, hidden = rosters_from_grids(all_grids)
    searched = await s.search(needs_search(props, rosters))
    matched, unmatched = match_props(props, rosters, {k: v for k, v in searched.items() if not isinstance(v, str)}, hidden)
    with b._lock:
        b.prop_count += len(props)
        b.skipped += skipped
        b.matches += matched
        b.unmatched += unmatched
        b.errors |= {f"search {k}": v for k, v in searched.items() if isinstance(v, str)}


def build_board(week: int | None = None, *, background: bool = True, cache: GridCache | None = None,
                now: datetime | None = None) -> Board:
    """A fresh refresh for one NFL week (None = Statz's upcoming week). Returns at once and loads in a
    background thread (background=False loads before returning, for tests and scripts)."""
    b = Board(week=week, fetched_at=datetime.now(timezone.utc))
    run = lambda: asyncio.run(_load(b, week, cache or GridCache(), now or datetime.now(timezone.utc)))  # noqa: E731
    if background:
        threading.Thread(target=run, daemon=True, name="board-loader").start()
    else:
        run()
    return b
