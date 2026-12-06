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
  price_source: 'book' | 'event'  // book: fill from the order book; event: the event's best ask
  fill_price: number | null
  fill_contracts: number | null
  fillable: number | null
  thin: boolean
  book_error: string | null
  unpriced: boolean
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
  pricing: { done: number; total: number; pending?: number }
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
  stake: number
}

export type Pick = Record<string, string | number | null>
export type CalRow = { bucket: string; picks: number; predicted: number | null; actual: number | null }
export type Summary = { hits: number; misses: number; voids: number; pending: number; hit_rate: number | null
  staked: number; pnl: number; pnl_per_dollar: number | null; void_pnl: number }
export type Results = { path: string; summary: Summary | null; calibration: { p_adj: CalRow[]; p_raw: CalRow[] } | null; picks: Pick[] }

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
  // the server answers within ~1 s with the legs loaded and priced so far
  legs: (id: string, p: Params) => call<LegsResponse>(`/api/boards/${id}/legs?${query(p)}`, { signal: AbortSignal.timeout(30_000) }),
  leg: (id: string, slug: string, p: Params) => call<LegDetail>(`/api/boards/${id}/legs/${slug}?${query(p)}`),
  logPick: (id: string, slug: string, p: Params) =>
    call<{ logged: boolean; message: string }>(`/api/boards/${id}/legs/${slug}/pick?${query(p)}`, { method: 'POST' }),
  results: () => call<Results>('/api/results'),
  settle: () => call<{ settled: number; errors: Record<string, string> }>('/api/settle', { method: 'POST' }),
  settleByHand: (marketSlug: string, result: 'hit' | 'miss' | 'void') =>
    call<{ ok: boolean }>(`/api/picks/${marketSlug}/settle`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ result }) }),
}
