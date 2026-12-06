// Board components, ported from the NBA app's web/src/board.tsx with plain styling and the NFL changes:
// game load status, book / event price marking, usage and flags columns, season break in the last 10.
import type { ReactNode } from 'react'
import { useState } from 'react'
import type { Config, Game, Leg, Params } from './api'
import { etDateTime, etTime, price } from './format'
import { Card, EdgeBadge, HitSquares, Injury, Pills, PriceSource, ToggleChips } from './ui'

// ---------- Featured ----------

export function Featured({ leg, stake, onOpen, note }: { leg: Leg | null; stake: number; onOpen: (l: Leg) => void; note: ReactNode }) {
  return (
    <Card title="Featured">
      {!leg ? (
        <p className="px-4 py-6 text-center text-sm text-gray-600">{note}</p>
      ) : (
        <button onClick={() => onOpen(leg)} className="block w-full px-4 py-3 text-left hover:bg-gray-50">
          <div className="text-xs text-gray-600">{etDateTime(leg.kickoff)} ET · {leg.team} vs {leg.opponent}</div>
          <div className="mt-1 text-lg font-semibold">{leg.player}</div>
          <div className="text-2xl font-bold">{leg.stat} {leg.line}+</div>
          <div className="mt-2 flex items-center justify-between">
            <span className="text-sm">Edge (adj)</span>
            <EdgeBadge edge={leg.edge_adj} />
          </div>
          <dl className="mt-2 grid grid-cols-3 gap-2 text-center text-sm">
            <div className="rounded border border-gray-200 p-1"><dt className="text-xs text-gray-600">Ask</dt><dd className="font-semibold">{price(leg.ask)}</dd></div>
            <div className="rounded border border-gray-200 p-1"><dt className="text-xs text-gray-600">Fill ${stake}</dt><dd className="font-semibold">{price(leg.fill_price, 3)}</dd></div>
            <div className="rounded border border-gray-200 p-1"><dt className="text-xs text-gray-600">+ fee = cost</dt><dd className="font-semibold">{price(leg.cost, 3)}</dd></div>
          </dl>
          <div className="mt-2 flex items-center justify-between text-sm text-gray-700">
            <span>Streak <b>{leg.streak_label}</b></span><span>{leg.hits}/{leg.games} games</span>
          </div>
          <div className="mt-1"><HitSquares hits={leg.last10} seasons={leg.last10_seasons} /></div>
          <div className="mt-1 flex items-center justify-between text-sm">
            <Injury status={leg.injury} note={leg.injury_note} reserve={leg.injury_reserve} />
            {leg.flag_text && <span className="text-xs text-amber-800">{leg.flag_text}</span>}
          </div>
        </button>
      )}
    </Card>
  )
}

// ---------- Games ----------

function statusText(g: Game): { text: string; tone: string } {
  if (g.status === 'loaded') return { text: `${g.props} props`, tone: 'text-gray-600' }
  if (g.status === 'loading') return { text: 'loading…', tone: 'text-blue-800' }
  if (g.status === 'queued') return { text: 'queued', tone: 'text-gray-500' }
  if (g.status === 'final') return { text: 'final', tone: 'text-gray-500' }
  if (g.status.startsWith('error')) return { text: 'failed', tone: 'text-red-700' }
  return { text: 'no props', tone: 'text-gray-500' }
}

export function Games({ games, known, selected, onSelect }: { games: Game[]; known: boolean; selected: string | null; onSelect: (slug: string | null) => void }) {
  return (
    <Card title="Games">
      {!known ? (
        <p className="px-4 py-4 text-sm text-gray-600">Schedule not loaded yet.</p>
      ) : games.length === 0 ? (
        <p className="px-4 py-4 text-sm text-gray-600">No games this week.</p>
      ) : (
        <ul>
          {games.map((g) => {
            const st = statusText(g)
            const isSel = g.slug != null && selected === g.slug
            return (
              <li key={`${g.away.abbr}-${g.home.abbr}`} className="border-t border-gray-100 first:border-t-0">
                <button disabled={!g.slug || g.status !== 'loaded'} onClick={() => onSelect(isSel ? null : g.slug)}
                  title={g.status.startsWith('error') ? g.status : undefined}
                  className={`grid w-full grid-cols-[72px_1fr_auto] items-center gap-2 px-3 py-2 text-left text-sm disabled:cursor-default ${isSel ? 'bg-blue-50' : 'enabled:hover:bg-gray-50'}`}>
                  <span className="text-xs leading-4">
                    <span className="block text-gray-700">{g.kickoff ? etDateTime(g.kickoff).split(' · ')[0] : '—'}</span>
                    <span className="block text-gray-700">{g.kickoff ? etTime(g.kickoff) : ''}</span>
                    <span className={`block ${st.tone}`}>{st.text}</span>
                  </span>
                  <span>
                    <span className="block">{g.away.abbr}</span>
                    <span className="block">@ {g.home.abbr}</span>
                  </span>
                  <span className="text-right text-xs tabular-nums text-gray-700">
                    <span className="block">{g.away.projected_points?.toFixed(1) ?? '—'} · {g.away.win_probability?.toFixed(0) ?? '—'}%</span>
                    <span className="block">{g.home.projected_points?.toFixed(1) ?? '—'} · {g.home.win_probability?.toFixed(0) ?? '—'}%</span>
                  </span>
                </button>
              </li>
            )
          })}
        </ul>
      )}
      <p className="border-t border-gray-200 px-3 py-2 text-xs text-gray-600">Statz projected score · win chance. Click a loaded game to filter the board.</p>
    </Card>
  )
}

// ---------- Filters ----------

const HIDES: Record<string, string> = {
  usage: 'Usage dropping', short_week: 'Short week', blowout: 'Blowout risk', projection: 'Projection below line', injury: 'Injury-listed',
}

export function FilterPanel({ p, set, cfg }: { p: Params; set: (patch: Partial<Params>) => void; cfg: Config }) {
  const [open, setOpen] = useState(false)
  const [adv, setAdv] = useState(false)
  return (
    <div className="mx-3 mt-3 rounded border border-gray-300">
      <button aria-expanded={open} onClick={() => setOpen(!open)} className="flex w-full justify-between px-3 py-2 text-left text-sm">
        <span><b>Filters</b> <span className="text-gray-600">streak ≥ {p.min_streak} (≥ {p.min_season} this season) · ask ≤ {p.max_price.toFixed(2)} · stake ${p.stake}{p.hide.length ? ` · hiding ${p.hide.length} flag${p.hide.length > 1 ? 's' : ''}` : ''}</span></span>
        <span aria-hidden>{open ? '▴' : '▾'}</span>
      </button>
      {open && (
        <div className="grid gap-x-6 gap-y-3 border-t border-gray-200 p-3 text-sm md:grid-cols-2">
          <NumberField label="Min streak (games)" value={p.min_streak} min={1} max={15} step={1} onChange={(v) => set({ min_streak: v })} />
          <NumberField label="… of which this season, at least" value={p.min_season} min={0} max={15} step={1} onChange={(v) => set({ min_season: v })} />
          <NumberField label="Max price (best ask)" value={p.max_price} min={0.5} max={0.99} step={0.01} onChange={(v) => set({ max_price: v })} />
          <NumberField label="Stake per leg ($)" value={p.stake} min={1} max={10000} step={5} onChange={(v) => set({ stake: v })} />
          <div className="flex items-center gap-2">
            <span className="text-gray-700">Rank by</span>
            <Pills options={[{ id: 'edge_adj', label: 'Edge (adj)' }, { id: 'edge_raw', label: 'Edge (raw)' }]} value={p.rank_by} onChange={(v) => set({ rank_by: v })} />
          </div>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={p.best} onChange={(e) => set({ best: e.target.checked })} />
            Highlight the best leg per game (display only)
          </label>
          <div className="md:col-span-2">
            <div className="mb-1 text-gray-700">Stats</div>
            <ToggleChips options={cfg.stats.map((s) => ({ id: s, label: s }))} selected={p.stats} onChange={(v) => set({ stats: v })} />
          </div>
          <div className="md:col-span-2">
            <div className="mb-1 text-gray-700">Hide flagged legs (flags always show in the table; an unknown “?” never hides)</div>
            <ToggleChips options={cfg.filters.map((f) => ({ id: f, label: HIDES[f] ?? f }))} selected={p.hide} onChange={(v) => set({ hide: v })} />
          </div>
          <NumberField label="Usage: last 3 below × window average" value={p.usage_ratio} min={0.3} max={1} step={0.05} onChange={(v) => set({ usage_ratio: v })} />
          <NumberField label="Short week: days since last game ≤" value={p.short_days} min={1} max={7} step={1} onChange={(v) => set({ short_days: v })} />
          <NumberField label="Blowout: either side's win chance ≥ (%)" value={p.blowout} min={50} max={99} step={1} onChange={(v) => set({ blowout: v })} />
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-gray-700">Projection below line +</span>
            <SmallNumber label="yds" value={p.proj_yds} onChange={(v) => set({ proj_yds: v })} />
            <SmallNumber label="counts" value={p.proj_count} onChange={(v) => set({ proj_count: v })} />
            <SmallNumber label="TDs" value={p.proj_td} onChange={(v) => set({ proj_td: v })} />
          </div>
          <div className="md:col-span-2">
            <div className="mb-1 text-gray-700">Injury statuses the injury filter hides (“Reserve” = IR, PUP, NFI)</div>
            <ToggleChips options={cfg.injury_choices.map((s) => ({ id: s, label: s }))} selected={p.inj} onChange={(v) => set({ inj: v })} />
          </div>
          <div className="md:col-span-2">
            <button aria-expanded={adv} onClick={() => setAdv(!adv)} className="text-xs font-medium text-blue-800">{adv ? '▾' : '▸'} Advanced</button>
            {adv && (
              <div className="mt-2 grid gap-x-6 gap-y-3 md:grid-cols-2">
                <NumberField label="Prior weight k (games)" value={p.k} min={0} max={50} step={1} onChange={(v) => set({ k: v })} />
                <NumberField label="Prior mean m (capped at his hit rate)" value={p.m} min={0.5} max={0.99} step={0.01} onChange={(v) => set({ m: v })} />
                <label className="flex items-center gap-2">
                  <span className="text-gray-700">Fee tier</span>
                  <select value={p.tier} onChange={(e) => set({ tier: e.target.value })} className="rounded border border-gray-300 px-1 py-0.5">
                    {Object.entries(cfg.fee_tiers).map(([name, theta]) => <option key={name} value={name}>{name} · θ {theta}</option>)}
                  </select>
                </label>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-gray-700">Near miss within</span>
                  <SmallNumber label="yds" value={p.nm_yds} onChange={(v) => set({ nm_yds: v })} />
                  <SmallNumber label="pass yds" value={p.nm_pass_yds} onChange={(v) => set({ nm_pass_yds: v })} />
                  <SmallNumber label="counts" value={p.nm_count} onChange={(v) => set({ nm_count: v })} />
                  <SmallNumber label="TD / INT" value={p.nm_td} onChange={(v) => set({ nm_td: v })} />
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

function NumberField({ label, value, min, max, step, onChange }: { label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void }) {
  return (
    <label className="flex items-center justify-between gap-2">
      <span className="text-gray-700">{label}</span>
      <input type="number" value={value} min={min} max={max} step={step}
        onChange={(e) => { const v = Number(e.target.value); if (e.target.value !== '' && v >= min && v <= max) onChange(v) }}
        className="w-20 rounded border border-gray-300 px-1 py-0.5 text-right" />
    </label>
  )
}

function SmallNumber({ label, value, onChange }: { label: string; value: number; onChange: (v: number) => void }) {
  return (
    <label className="flex items-center gap-1 text-xs">
      <input type="number" min={0} max={50} step={1} value={value} aria-label={label}
        onChange={(e) => e.target.value !== '' && Number(e.target.value) >= 0 && onChange(Number(e.target.value))}
        className="w-12 rounded border border-gray-300 px-1 py-0.5 text-right" />
      {label}
    </label>
  )
}

// ---------- Board table ----------

/** What a leg's edge was computed from, for the price cells' tooltip. */
function costTip(l: Leg): string {
  if (l.unpriced) return `order book has no asks (event ask ${price(l.ask)})`
  if (l.price_source === 'event') return `event best ask ${price(l.ask)} + fee ${price(l.fee, 3)}${l.book_error ? ` · order book failed: ${l.book_error}` : ' · order book not read yet'}`
  const thin = l.thin ? ` · thin: only $${(l.fillable ?? 0).toFixed(2)} fillable` : ''
  return `fill ${price(l.fill_price, 3)} + fee ${price(l.fee, 3)} (event ask ${price(l.ask)})${thin}`
}

export function BoardTable({ legs, rankBy, onOpen }: { legs: Leg[]; rankBy: string; onOpen: (l: Leg) => void }) {
  const th = 'px-1.5 py-2 font-medium'
  return (
    <div className="overflow-x-auto">
      <table className="w-full whitespace-nowrap text-sm">
        <thead className="border-b border-gray-300 text-left text-xs text-gray-600">
          <tr>
            <th className={`${th} text-right`}>#</th>
            <th className={th}>Player</th>
            <th className={th}>Leg</th>
            <th className={th}>Injury</th>
            <th className={`${th} text-right`}>Ask</th>
            <th className={`${th} text-right`}>Fill</th>
            <th className={`${th} text-right`}>Fee</th>
            <th className={`${th} text-center ${rankBy === 'edge_adj' ? 'text-blue-800' : ''}`}>Edge (adj)</th>
            <th className={`${th} text-right ${rankBy === 'edge_raw' ? 'text-blue-800' : ''}`}>Edge (raw)</th>
            <th className={th}>Streak</th>
            <th className={th}>Last 10</th>
            <th className={`${th} text-right`}>H/G</th>
            <th className={`${th} text-right`}>Comfort</th>
            <th className={`${th} text-right`} title="Last 3 games' attempts / carries / targets vs the window average">Usage</th>
            <th className={th}>Flags</th>
          </tr>
        </thead>
        <tbody>
          {legs.map((l, i) => (
            <tr key={l.market_slug} tabIndex={0} onClick={() => onOpen(l)} onKeyDown={(e) => e.key === 'Enter' && onOpen(l)}
              className={`cursor-pointer border-t border-gray-100 hover:bg-gray-50 focus:bg-blue-50 focus:outline-none ${l.injury === 'Out' ? 'text-gray-400' : ''} ${l.best ? 'bg-green-50' : ''}`}>
              <td className="px-1.5 py-1.5 text-right">{i + 1}</td>
              <td className="px-1.5">
                <div>{l.best ? '★ ' : ''}{l.player}</div>
                <div className="text-xs text-gray-600">{l.team} vs {l.opponent} · {l.day} {etTime(l.kickoff)}</div>
              </td>
              <td className="px-1.5 font-medium">{l.stat} {l.line}+</td>
              <td className="px-1.5"><Injury status={l.injury} note={l.injury_note} reserve={l.injury_reserve} /></td>
              <td className="px-1.5 text-right tabular-nums text-gray-700">{price(l.ask)}</td>
              <td className="px-1.5 text-right tabular-nums" title={costTip(l)}>
                <span className="inline-flex items-center gap-1">
                  {l.price_source === 'book' ? `${price(l.fill_price, 3)}${l.thin ? '*' : ''}` : price(l.ask)}
                  <PriceSource source={l.price_source} />
                </span>
              </td>
              <td className="px-1.5 text-right tabular-nums text-gray-700">{price(l.fee, 3)}</td>
              <td className="px-1.5 text-center" title={costTip(l)}><EdgeBadge edge={l.edge_adj} /></td>
              <td className="px-1.5 text-right tabular-nums">{l.edge_raw == null ? '—' : `${l.edge_raw >= 0 ? '+' : '−'}${Math.abs(l.edge_raw * 100).toFixed(1)}`}</td>
              <td className="px-1.5">{l.streak_label}</td>
              <td className="px-1.5"><HitSquares hits={l.last10} seasons={l.last10_seasons} size={12} /></td>
              <td className="px-1.5 text-right">{l.hits}/{l.games}</td>
              <td className="px-1.5 text-right">{l.comfort == null ? '—' : l.comfort.toFixed(0)}</td>
              <td className="px-1.5 text-right">{l.usage_ratio == null ? '—' : l.usage_ratio.toFixed(2)}</td>
              <td className="px-1.5 text-xs text-amber-800">{l.flag_text}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
