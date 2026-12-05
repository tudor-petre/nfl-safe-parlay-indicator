# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## State of the repo

Spec approved, no code yet. `docs/SPEC.md` and `docs/DATA_SOURCES.md` (verified API facts) are the
source of truth. Don't start building until the spec is approved, and
don't silently change a rule the spec marks as a decision for Tudor (e.g. the qualifying rule).

This is the NFL sibling of the **NBA Safe Parlay Indicator** at `~/Developer/safe-parlay-indicator`
(package `src/spi/`): anything the spec doesn't change (fill walk, fee, edge, `p_adj`, flags, pick
log, UI layout) works exactly as in the NBA app. Copy its patterns rather than reinventing them,
notably `src/spi/sources/statz.py` (MCP client; works for NFL with only the URL changed) and the 429
`Retry-After` handling in `src/spi/sources/polymarket.py`.

## Stack and commands

Python package `src/nfl_spi/` (sources in `src/nfl_spi/sources/`), FastAPI `api.py` (serves JSON +
the built `web/dist`), React/Vite/TypeScript/Tailwind frontend in `web/`, plain styling.

- `uv run python api.py`: builds `web/` if its sources changed, serves http://localhost:8000
  (`--no-build` skips the build)
- `uv run pytest` / `uv run pytest tests/test_smoke.py::test_health`
- `cd web && npm run dev` (proxies `/api` to :8000), `npm run build`, `npm run lint`
- `nfl-backtest/` (gitignored, local only): qualifying-rule backtest on nflverse data,
  `cd nfl-backtest && uv run python backtest.py ladders.json`

## Architecture (from the spec)

Each refresh: **Polymarket US props → match to Statz players → Statz game history → analytics →
filter/rank/render.**

- **Props:** public Polymarket US market-data API (no key), one event call per game for the chosen
  NFL week; keep only the in-scope `sportsMarketType`s. `/book` is fetched only for legs that pass
  the filters and is the source of truth for fills.
- **Stats:** Statz NFL has no per-player game log. History comes from
  `get_team_game_by_game(team, stat, last=15)`, cached on disk keyed by (team, stat, team's last
  game id). Injuries are fetched every refresh, never cached.
- **All Statz access lives in `sources/statz_nfl.py`**, so the fallback (`nflreadpy`) touches one file.
- The **app** talks to Statz as its own MCP client at `https://statz.ai/nfl/mcp` (no key;
  `https://statz.ai/mcp` is the *soccer* server). The claude.ai Statz NFL connector only serves
  Claude in a session and is not a data path for the app.
- Every Polymarket gateway call (events and `/book`) is spaced by `GATEWAY_MIN_INTERVAL`, because
  they share one rate limit.
- Tunable thresholds, the stat list and per-stat near-miss tolerances live in `config.py`.

## Data facts that drive the logic

- In Statz grids, a **blank** cell means "didn't play / no figure" and doesn't break or extend a
  streak; **0** means played and recorded none (verified 2026-12-05: WRs with no carries show 0 in the
  carries grid). Players with fewer than 5 games for the team are hidden from the grid, so they show
  as "Unmatched", not as missing data.
- Statz `touchdowns` = rushing + receiving only; Polymarket's anytime TD also counts return and
  fumble-recovery TDs (known gap).
- Polymarket DNP rule: one snap of any kind counts as playing. So a Statz blank can't be settled as a
  void: the pick log keeps it **pending** until a manual resolution.
- YES best ask is `bestAskQuote.value`. A market side's `price` is the best *bid* (or the ask when
  there is no bid), so never use it as the ask.
- Anything still marked `[unverified]` in the spec must be checked before code depends on it.
- Statz test fixtures must be synthetic (Statz's terms forbid redistributing its data).

## Repo rules

Public repo (Tudor's choice): `.env`, `data/` (cache, `picks.csv`) and `.mcp.local.json` are
gitignored; never commit tokens or Statz endpoint details. Statz's terms on scripted MCP use are an
open question with their support.
