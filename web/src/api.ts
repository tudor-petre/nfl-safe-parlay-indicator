// Typed client for api.py. Every number shown in the UI comes from these responses; nothing is computed
// or invented client-side beyond formatting. Ported from the NBA app's web/src/api.ts.

export type TeamLine = { abbr: string; name: string; projected_points: number | null; win_probability: number | null }

export type Game = {
  slug: string | null  // Polymarket event slug; null when Polymarket lists no props for it
  away: TeamLine
  home: TeamLine
  kickoff: string | null
  final: boolean
  status: string  // queued / loading / loaded / error: ... / final / started or no props listed
  props: number
}

export type BoardSummary = {
  id: string
  week: number | null
  fetched_at: string
  done: boolean
  sources: Record<string, string | null>
  statz_errors: Record<string, string>
  prop_count: number
  matched: number
  games: Game[]
  games_known: boolean
  skipped: string[]
  skipped_count: number
  unmatched: { player: string; team: string; reason: string; props: number }[]
}

export type Leg = {
  player: string
  team: string
  opponent: string
  statz_team: string
  kickoff: string
  date: string  // New York game day, YYYY-MM-DD
  game_id: string
  stat: string
  line: number
  ask: number
  bid: number | null
  spread: number | null
  fee: number | null
  cost: number | null
  edge_adj: number | null
  edge_raw: number | null
  p_adj: number | null
  p_raw: number | null
  streak: number
  streak_season: number
  streak_label: string
  hits: number
  games: number
  games_missed: number
  hit_rate: number | null
  comfort: number | null
  min_margin: number | null
  avg_margin: number | null
  near_misses: number
  std: number | null
  usage_ratio: number | null
  injury: string
  injury_reserve: boolean
  injury_note: string
  projection: number | null
  proj_margin: number | null
  flag_text: string
  flag_usage: boolean | null  // each flag: true / false / null = couldn't be computed
  flag_short_week: boolean | null
  flag_blowout: boolean | null
  flag_projection: boolean | null
  flag_injury: boolean | null
  flag_weather: boolean | null
  weather_roof: 'dome' | 'retractable' | 'open' | null  // home stadium
  weather_wind: number | null  // kickoff hour: mph
  weather_precip: number | null  // in/hr
  weather_snow: number | null  // in/hr
  weather_temp: number | null  // °F
  weather_error: string | null  // forecast unavailable (Open-Meteo down, or no data for the kickoff hour yet)
  flag_defense: boolean | null  // opponent top-5 on def_stat; null = too early or no ranks (informational, never "?")
  def_stat: string | null  // Statz team stat the leg is matched against (null: ATT, CAR, INT)
  def_rank: number | null  // opponent's rank, 1 = fewest allowed; tied teams share a rank
  def_value: number | null
  def_avg: number | null  // league mean of the stat
  def_tied: boolean | null  // rank shared with another team
  def_games: number | null  // opponent's games this season (rank shown from 4)
  def_name: string | null  // opponent's full name (Statz)
  team_mismatch: boolean
  match_method: string
  dnp_rule: string
  market_url: string
  market_slug: string
  last10: boolean[]  // newest first
  last10_seasons: number[]
  best?: boolean
}

export type LegsResponse = {
  total_matched: number
  passing: number
  legs: Leg[]
  featured: Leg | null
  loading: boolean
}

export type GameRow = { date: string; season: number; value: number; usage: number | null; hit: boolean }
export type LegDetail = {
  leg: Leg
  games: GameRow[]  // newest first
  rules_text: string
  depth: { asks: [number, number][]; bids: [number, number][] } | null
  depth_error: string | null
}

export type Params = {
  k: number
  m: number
  tier: string
  nm_yds: number
  nm_pass_yds: number
  nm_count: number
  nm_td: number
  min_streak: number
  min_season: number
  max_price: number
  min_hit_rate: number | null  // hits/games 0-1; null = toggle off
  group: string
  stats: string[]
  date: string | null  // the game day shown (YYYY-MM-DD)
  rank_by: 'edge_adj' | 'edge_raw'
  hide: string[]
  usage_ratio: number
  short_days: number
  blowout: number
  proj_yds: number
  proj_count: number
  proj_td: number
  inj: string[]
  game: string | null
  best: boolean
}

export type Pick = Record<string, string | number | null>
export type CalRow = { bucket: string; picks: number; predicted: number | null; actual: number | null }
export type Summary = { hits: number; misses: number; voids: number; pending: number; hit_rate: number | null
  staked: number; pnl: number; pnl_per_dollar: number | null; void_pnl: number }

// --- combos: only legs the user ticked or typed in ---
export type ManualRef = { player: string; stat: string; line: number; date: string; statz_slug?: string | null }
export type LegRef = { board_id?: string; slug?: string; manual?: ManualRef }
/** What the checker and the combo panel show for one leg (a board Leg or a resolved manual leg). */
export type PanelLeg = {
  player: string; team: string; opponent: string; stat: string; line: number; kickoff: string; date?: string; game_date?: string
  p_adj: number | null; p_raw: number | null; ask: number | null; edge_adj: number | null; injury: string; flag_text: string
  market_slug: string
}
export type Picked = { key: string; ref: LegRef; leg: PanelLeg }
export type Check = { p_all: number | null; fair_multiplier: number | null; ev_per_dollar: number | null
  same_game: string[]; same_player: string[]; rough: boolean; missing_p: number }
export type ComboLeg = {
  leg_no: number; source: 'board' | 'manual'; player: string; team: string; opponent: string; stat: string; line: number
  game_date: string; kickoff: string; ask: number | null; cost: number | null; p_raw: number | null; p_adj: number | null
  edge_adj: number | null; streak: number | null; injury: string; flags: string; status: string; actual: number | null
  settled_by: string | null; note: string; settlement_px: number | null; lfmp: number | null; market_slug: string
}
export type Combo = {
  combo_id: string; placed_at: string; cost: number; multiplier: number; status: string; payout: number | null
  pnl: number | null; note: string; legs: ComboLeg[]; p_all: number | null; fair_multiplier: number | null
  same_game: string[]; same_player: string[]; waiting_on: string | null
}
export type ComboSummary = { won: number; lost: number; lfmp: number; review: number; pending: number; cost: number; payout: number; pnl: number; roi: number | null }
export type Source = 'all' | 'combo' | 'single'
export type Results = {
  paths: { combos: string; legs: string; single: string }
  summary: ComboSummary | null
  combos: Combo[]
  calibration: { p_adj: CalRow[]; p_raw: CalRow[] }
  source: Source
  single: { summary: Summary; picks: Pick[] } | null
}

export type Config = {
  stats: string[]
  groups: Record<string, string[]>
  fee_tiers: Record<string, number>
  defaults: Params
  filters: string[]
  injury_choices: string[]
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, init)
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`
    try {
      const body = await r.json()
      if (body?.detail) msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch { /* not JSON */ }
    throw new Error(msg)
  }
  return r.json() as Promise<T>
}

function query(p: Params): string {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(p)) {
    if (v === null || v === undefined) continue
    if (Array.isArray(v)) {
      if (k === 'inj' && v.length === 0) q.append('inj', '')  // empty list = hide no statuses
      v.forEach((x) => q.append(k, String(x)))
    } else q.set(k, String(v))
  }
  return q.toString()
}

export const api = {
  config: () => call<Config>('/api/config'),
  newBoard: (week: number | null) =>
    call<BoardSummary>('/api/boards', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ week }) }),
  summary: (id: string) => call<BoardSummary>(`/api/boards/${id}`),
  legs: (id: string, p: Params) => call<LegsResponse>(`/api/boards/${id}/legs?${query(p)}`, { signal: AbortSignal.timeout(30_000) }),
  leg: (id: string, slug: string, p: Params) => call<LegDetail>(`/api/boards/${id}/legs/${slug}?${query(p)}`),
  results: (source: Source = 'all') => call<Results>(`/api/results?source=${source}`),
  settle: () => call<{ settled: number; errors: Record<string, string> }>('/api/settle', { method: 'POST' }),
  settleByHand: (marketSlug: string, result: Result) => call<{ ok: boolean }>(`/api/picks/${marketSlug}/settle`, json('POST', { result })),
  manualLeg: (m: ManualRef, p: Params) => call<PanelLeg>(`/api/manual-leg?${query(p)}`, json('POST', m)),
  check: (legs: PanelLeg[], multiplier: number | null) => call<Check>('/api/check', json('POST', { legs, multiplier })),
  logCombo: (legs: LegRef[], cost: number, multiplier: number, note: string, p: Params) =>
    call<{ combo_id: string; message: string }>(`/api/combos?${query(p)}`, json('POST', { legs, cost, multiplier, note })),
  editCombo: (id: string, patch: { cost?: number; multiplier?: number; note?: string }) => call<{ ok: boolean }>(`/api/combos/${id}`, json('PATCH', patch)),
  deleteCombo: (id: string) => call<{ ok: boolean }>(`/api/combos/${id}`, { method: 'DELETE' }),
  removeComboLeg: (id: string, legNo: number) => call<{ ok: boolean }>(`/api/combos/${id}/legs/${legNo}`, { method: 'DELETE' }),
  addComboLeg: (id: string, ref: LegRef, p: Params) => call<{ ok: boolean }>(`/api/combos/${id}/legs?${query(p)}`, json('POST', ref)),
  setLfmp: (id: string, legNo: number, lfmp: number | null) => call<{ ok: boolean }>(`/api/combos/${id}/legs/${legNo}/lfmp`, json('PUT', { lfmp })),
  settleComboLeg: (id: string, legNo: number, result: Result, price?: number) =>
    call<{ ok: boolean }>(`/api/combos/${id}/legs/${legNo}/settle`, json('POST', { result, price })),
}

export type Result = 'hit' | 'miss' | 'void'
const json = (method: string, body: unknown) => ({ method, headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })
