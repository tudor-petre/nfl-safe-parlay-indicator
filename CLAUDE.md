# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## State of the repo

Spec approved; v1 is being built in steps (0 skeleton, 1 Polymarket source, 2 Statz source,
3 matching, 4 analytics, 5 filters, 6 board + API, 7 UI, 8 pick log), one commit per step, stopping
after each for Tudor's review. Since then: combos (checker + log of placed combos, ported from the
NBA app's PR #2), which also removed the stake and the background order-book pricing.
`docs/SPEC.md` and `docs/DATA_SOURCES.md` (verified API facts) are the source of truth. Don't
silently change a rule the spec marks as a decision for Tudor (e.g. the qualifying rule, kept at 8/4
after a backtest).

This is the NFL sibling of the **NBA Safe Parlay Indicator** at `~/Developer/safe-parlay-indicator`
(package `src/spi/`): anything the spec doesn't change (fee, edge, `p_adj`, flags, combo checker and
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
  NFL week; keep only the in-scope `sportsMarketType`s.
- **Pricing (Tudor's decision, 2026-12-06, replacing step 6's book pricing; SPEC.md "Pipeline").**
  No stake: edge = p − (best ask + fee), priced on the event's `bestAskQuote`. `/book` is read only
  for the leg the user opens (order depth). Games still load **progressively** (the board shows each
  game as its event call returns), since the gateway allows only about one call per 2 s.
- **No combo builder.** The board is a ranked list of single legs; the user builds combos himself.
  Allowed: a pre-bet checker that evaluates only the legs he ticked, and a log of combos he already
  placed (`src/nfl_spi/combos.py`). Never suggest, rank or auto-select combos.
- **Stats:** Statz NFL has no per-player game log. History comes from
  `get_team_game_by_game(team, stat, last=15)`, cached on disk keyed by (team, stat, team's last
  game id). Injuries are fetched every refresh, never cached.
- **All Statz access lives in `src/nfl_spi/sources/statz_nfl.py`**, so the fallback (`nflreadpy`)
  touches one file. Projections come from `get_player_projections(team)` (includes COMP / ATT).
- The **app** talks to Statz as its own MCP client at `https://statz.ai/nfl/mcp` (no key;
  `https://statz.ai/mcp` is the *soccer* server). The claude.ai Statz NFL connector only serves
  Claude in a session and is not a data path for the app.
- Every Polymarket gateway call (events, `/book`, a manual leg's event lookup) is spaced by
  `GATEWAY_MIN_INTERVAL` (2.0 s, measured), because they share one rate limit.
- Team codes: Statz uses ESPN abbreviations; Polymarket's match them uppercased except `WAS` → `WSH`.
- Tunable thresholds, the stat list and per-stat near-miss tolerances live in `config.py`.

## Data facts that drive the logic

- In Statz grids, a **blank** cell means "didn't play / no figure" and doesn't break or extend a
  streak; **0** means played and recorded none (verified 2026-12-05: WRs with no carries show 0 in the
  carries grid). Players with fewer than 5 games for the team are hidden from the grid, so they show
  as "Unmatched", not as missing data.
- Statz `touchdowns` = rushing + receiving only; Polymarket's anytime TD also counts return and
  fumble-recovery TDs (known gap).
- Polymarket DNP rule: one snap of any kind counts as playing. So a Statz blank can't be settled as a
  void: a leg stays **pending** until Polymarket resolves it or the user settles it by hand. A void
  (no snap, or postponed > 48 h) resolves between 0 and 1; in a combo that leg pays its LFMP, which the
  user confirms ("needs review"), with Polymarket's resolved price offered as the suggestion.
- YES best ask is `bestAskQuote.value`. A market side's `price` is the best *bid* (or the ask when
  there is no bid), so never use it as the ask.
- Anything still marked `[unverified]` in the spec must be checked before code depends on it.
- Statz test fixtures must be synthetic (Statz's terms forbid redistributing its data).

## Repo rules

Public repo (Tudor's choice): `.env`, `data/` (cache, `combos.csv`, `combo_legs.csv`, the old
`picks.csv`; `data/*.csv` is listed too) and `.mcp.local.json` are gitignored; never commit tokens or
Statz endpoint details. Statz's terms on scripted MCP use are an
open question with their support.
