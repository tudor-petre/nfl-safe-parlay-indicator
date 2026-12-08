// Board components, ported from the NBA app's web/src/board.tsx. Dark theme, ESPN-like layout (card
// sections, compact game rows with team rows, dense table with small uppercase headers), no logos.
import type { ReactNode } from 'react'
import { useState } from 'react'
import type { Config, Game, Leg, Params, TeamLine } from './api'
import { etDateTime, etTime, longDate, price } from './format'
import { flagExplanations } from './flags'
import { ArrowButton, Card, EdgeBadge, FlagButton, FlagList, HitSquares, Injury, Pills, TeamAccent, TH, ToggleChips } from './ui'

/** "Safer" highlight: ask + edge (adj) in points / 100 at or above this. */
export const SAFER_MIN = 0.88
export const isSafer = (l: Leg) => l.edge_adj != null && l.ask + l.edge_adj >= SAFER_MIN - 1e-9

// ---------- Featured ----------

export function Featured({ leg, p, onOpen, note }: { leg: Leg | null; p: Params; onOpen: (l: Leg) => void; note: ReactNode }) {
  const flags = leg ? flagExplanations(leg, p) : []
  return (
    <Card title="Featured">
      {!leg ? (
        <p className="px-4 py-8 text-center text-sm text-neutral-400">{note}</p>
      ) : (
        <>
          <button onClick={() => onOpen(leg)} className="press block w-full px-4 pb-3 pt-4 text-left hover:bg-neutral-800/40">
            <div className="text-xs text-neutral-400">{etDateTime(leg.kickoff)} ET</div>
            <div className="mt-2 flex items-stretch gap-3">
              <TeamAccent abbr={leg.team} className="h-auto" />
              <div className="min-w-0">
                <div className="truncate text-lg font-semibold">{leg.player}</div>
                <div className="text-xs text-neutral-400">{leg.team} vs {leg.opponent}</div>
                <div className="mt-1 text-3xl font-extrabold tracking-tight">{leg.stat} {leg.line}+</div>
              </div>
            </div>
            <div className="mt-3 flex items-center justify-between">
              <span className="text-sm text-neutral-300">Edge (adj), points</span>
              <EdgeBadge edge={leg.edge_adj} big />
            </div>
            <dl className="mt-3 grid grid-cols-3 gap-2 text-center text-sm">
              <Box k="Best ask" v={price(leg.ask)} />
              <Box k="Fee" v={price(leg.fee, 3)} />
              <Box k="Cost" v={price(leg.cost, 3)} />
            </dl>
            <div className="mt-3 flex items-center justify-between text-sm text-neutral-300">
              <span>Streak <b className="text-neutral-100">{leg.streak_label}</b></span><span>{leg.hits}/{leg.games} games</span>
            </div>
            <div className="mt-1.5"><HitSquares hits={leg.last10} seasons={leg.last10_seasons} size={16} /></div>
            <div className="mt-2 text-sm">Injury: <Injury status={leg.injury} note={leg.injury_note} reserve={leg.injury_reserve} /></div>
          </button>
          {flags.length > 0 && <div className="border-t border-neutral-800 px-4 py-3 text-[13px]"><FlagList items={flags} /></div>}
        </>
      )}
    </Card>
  )
}

const Box = ({ k, v }: { k: string; v: string }) => (
  <div className="rounded-md border border-neutral-800 p-1"><dt className="text-[11px] text-neutral-400">{k}</dt><dd className="font-semibold">{v}</dd></div>
)

// ---------- Games (one game day) ----------

function statusText(g: Game): { text: string; tone: string } {
  if (g.status === 'loaded') return { text: `${g.props} props`, tone: 'text-neutral-400' }
  if (g.status === 'loading') return { text: 'loading…', tone: 'text-sky-400' }
  if (g.status === 'queued') return { text: 'queued', tone: 'text-neutral-500' }
  if (g.status === 'final') return { text: 'final', tone: 'text-neutral-500' }
  if (g.status.startsWith('error')) return { text: 'failed', tone: 'text-red-400' }
  return { text: 'no props', tone: 'text-neutral-500' }
}

const nickname = (t: TeamLine) => t.name.split(' ').at(-1) ?? t.abbr

function TeamRow({ t, at }: { t: TeamLine; at?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-2">
      <span className="flex min-w-0 items-center gap-2"><TeamAccent abbr={t.abbr} className="h-4" /><span className="truncate"><span className="font-semibold text-neutral-100">{at ? '@ ' : ''}{nickname(t)}</span> <span className="text-xs text-neutral-500">{t.abbr}</span></span></span>
      <span className="shrink-0 text-xs tabular-nums text-neutral-400">{t.projected_points?.toFixed(1) ?? '—'} · <span className={t.win_probability != null && t.win_probability >= 50 ? 'text-neutral-100' : ''}>{t.win_probability?.toFixed(0) ?? '—'}%</span></span>
    </div>
  )
}

export function Games({ day, games, known, selected, onSelect, onPrev, onNext, prevDisabled }: {
  day: string | null; games: Game[]; known: boolean; selected: string | null; onSelect: (slug: string | null) => void
  onPrev: () => void; onNext: () => void; prevDisabled: boolean
}) {
  return (
    <Card>
      <div className="flex items-center justify-between gap-1 border-b border-neutral-800 px-2 py-2">
        <ArrowButton dir="left" label="Previous game day" onClick={onPrev} disabled={prevDisabled || !day} />
        <h2 className="text-center text-[15px] font-semibold">{day ? longDate(day) : 'Games'}</h2>
        <ArrowButton dir="right" label="Next game day" onClick={onNext} disabled={!day} />
      </div>
      {!known ? (
        <p className="px-4 py-4 text-sm text-neutral-400">Loading the schedule…</p>
      ) : games.length === 0 ? (
        <p className="px-4 py-4 text-sm text-neutral-400">No games on this day.</p>
      ) : (
        <ul className="divide-y divide-neutral-800">
          {games.map((g) => {
            const st = statusText(g)
            const isSel = g.slug != null && selected === g.slug
            return (
              <li key={`${g.away.abbr}-${g.home.abbr}`}>
                <button disabled={!g.slug || g.status !== 'loaded'} onClick={() => onSelect(isSel ? null : g.slug)}
                  aria-pressed={isSel} title={g.status.startsWith('error') ? g.status : 'Show only this game on the board'}
                  className={`grid w-full grid-cols-[66px_1fr] gap-2 px-3 py-2.5 text-left text-sm disabled:cursor-default ${isSel ? 'bg-sky-950/40' : 'enabled:hover:bg-neutral-800/50'}`}>
                  <span className="text-xs leading-5">
                    <span className="block font-semibold text-neutral-200">{g.kickoff ? etTime(g.kickoff) : '—'}</span>
                    <span className={`block whitespace-nowrap text-[11px] ${st.tone}`}>{st.text}</span>
                  </span>
                  <span className="min-w-0 space-y-1"><TeamRow t={g.away} /><TeamRow t={g.home} at /></span>
                </button>
              </li>
            )
          })}
        </ul>
      )}
      <p className="border-t border-neutral-800 px-3 py-2 text-[11px] text-neutral-500">Statz projected points · win chance. Click a loaded game to show only its legs.</p>
    </Card>
  )
}

// ---------- Filters ----------

const HIDES: Record<string, string> = {
  usage: 'Usage dropping', short_week: 'Short week', blowout: 'Blowout risk', projection: 'Projection below line', injury: 'Injury-listed', weather: 'Bad weather',
  defense: 'Hide legs vs top-5 D',
}

export function FilterPanel({ p, set, cfg, safer, onSafer }: { p: Params; set: (patch: Partial<Params>) => void; cfg: Config; safer: boolean; onSafer: (v: boolean) => void }) {
  const [open, setOpen] = useState(false)
  const [adv, setAdv] = useState(false)
  return (
    <div className="mx-3 mt-3 rounded-lg border border-neutral-800">
      <button aria-expanded={open} onClick={() => setOpen(!open)} className="flex w-full justify-between px-3 py-2 text-left text-sm hover:bg-neutral-800/40">
        <span><b>Filters</b> <span className="text-neutral-400">streak ≥ {p.min_streak} (≥ {p.min_season} this season) · ask ≤ {p.max_price.toFixed(2)}{p.min_hit_rate != null ? ` · hit rate ≥ ${Math.round(p.min_hit_rate * 100)}%` : ''} {p.hide.length ? ` · hiding ${p.hide.length} flag${p.hide.length > 1 ? 's' : ''}` : ''}{safer ? ' · Safer on' : ''}</span></span>
        <span aria-hidden className="text-neutral-400">{open ? '▴' : '▾'}</span>
      </button>
      {open && (
        <div className="grid gap-x-6 gap-y-3 border-t border-neutral-800 p-3 text-sm md:grid-cols-2">
          <NumberField label="Min streak (games)" value={p.min_streak} min={1} max={15} step={1} onChange={(v) => set({ min_streak: v })} />
          <NumberField label="… of which this season, at least" value={p.min_season} min={0} max={15} step={1} onChange={(v) => set({ min_season: v })} />
          <NumberField label="Max price (best ask)" value={p.max_price} min={0.5} max={0.99} step={0.01} onChange={(v) => set({ max_price: v })} />
          <div className="flex items-center gap-2 text-neutral-300">
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={p.min_hit_rate != null} onChange={(e) => set({ min_hit_rate: e.target.checked ? 0.7 : null })} className="accent-sky-500" />
              Min hit rate <span className="text-neutral-500">(hits / games)</span>
            </label>
            {p.min_hit_rate != null && (
              <select aria-label="Minimum hit rate" value={p.min_hit_rate} onChange={(e) => set({ min_hit_rate: Number(e.target.value) })}
                className="rounded border border-neutral-700 bg-neutral-900 px-1.5 py-0.5 text-neutral-100">
                {[0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1].map((v) => <option key={v} value={v}>{Math.round(v * 100)}%</option>)}
              </select>
            )}
          </div>
          <div className="flex items-center gap-2">
            <span className="text-neutral-300">Rank by</span>
            <Pills options={[{ id: 'edge_adj', label: 'Edge (adj)' }, { id: 'edge_raw', label: 'Edge (raw)' }]} value={p.rank_by} onChange={(v) => set({ rank_by: v })} />
          </div>
          <label className="flex items-center gap-2 text-neutral-300">
            <input type="checkbox" checked={p.best} onChange={(e) => set({ best: e.target.checked })} className="accent-sky-500" />
            Highlight the best leg per game (display only)
          </label>
          <label className="flex items-center gap-2 text-neutral-300 md:col-span-2">
            <input type="checkbox" checked={safer} onChange={(e) => onSafer(e.target.checked)} className="accent-sky-500" />
            <span><b className="text-neutral-100">Safer</b>: highlight legs where ask + edge (adj) / 100 is {SAFER_MIN} or higher <span className="text-neutral-500">(display only; nothing is hidden)</span></span>
          </label>
          <div className="md:col-span-2">
            <div className="mb-1 text-neutral-300">Stats</div>
            <ToggleChips options={cfg.stats.map((s) => ({ id: s, label: s }))} selected={p.stats} onChange={(v) => set({ stats: v })} />
          </div>
          <div className="md:col-span-2">
            <div className="mb-1 text-neutral-300">Hide flagged legs <span className="text-neutral-500">(flags always show in the table; an unknown “?” never hides)</span></div>
            <ToggleChips options={cfg.filters.map((f) => ({ id: f, label: HIDES[f] ?? f }))} selected={p.hide} onChange={(v) => set({ hide: v })} />
          </div>
          <NumberField label="Usage: last 3 below × window average" value={p.usage_ratio} min={0.3} max={1} step={0.05} onChange={(v) => set({ usage_ratio: v })} />
          <NumberField label="Short week: days since last game ≤" value={p.short_days} min={1} max={7} step={1} onChange={(v) => set({ short_days: v })} />
          <NumberField label="Blowout: either side's win chance ≥ (%)" value={p.blowout} min={50} max={99} step={1} onChange={(v) => set({ blowout: v })} />
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-neutral-300">Projection below line +</span>
            <SmallNumber label="yds" value={p.proj_yds} onChange={(v) => set({ proj_yds: v })} />
            <SmallNumber label="counts" value={p.proj_count} onChange={(v) => set({ proj_count: v })} />
            <SmallNumber label="TDs" value={p.proj_td} onChange={(v) => set({ proj_td: v })} />
          </div>
          <div className="md:col-span-2">
            <div className="mb-1 text-neutral-300">Injury statuses the injury filter hides <span className="text-neutral-500">(“Reserve” = IR, PUP, NFI)</span></div>
            <ToggleChips options={cfg.injury_choices.map((s) => ({ id: s, label: s }))} selected={p.inj} onChange={(v) => set({ inj: v })} />
          </div>
          <div className="md:col-span-2">
            <button aria-expanded={adv} onClick={() => setAdv(!adv)} className="text-xs font-semibold text-sky-400">{adv ? '▾' : '▸'} Advanced</button>
            {adv && (
              <div className="mt-2 grid gap-x-6 gap-y-3 md:grid-cols-2">
                <NumberField label="Prior weight k (games)" value={p.k} min={0} max={50} step={1} onChange={(v) => set({ k: v })} />
                <NumberField label="Prior mean m (capped at his hit rate)" value={p.m} min={0.5} max={0.99} step={0.01} onChange={(v) => set({ m: v })} />
                <label className="flex items-center gap-2">
                  <span className="text-neutral-300">Fee tier</span>
                  <select value={p.tier} onChange={(e) => set({ tier: e.target.value })} className="rounded-md border border-neutral-700 bg-neutral-900 px-1 py-0.5">
                    {Object.entries(cfg.fee_tiers).map(([name, theta]) => <option key={name} value={name}>{name} · θ {theta}</option>)}
                  </select>
                </label>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-neutral-300">Near miss within</span>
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

const INPUT = 'rounded-md border border-neutral-700 bg-neutral-900 px-1 py-0.5 text-right'

function NumberField({ label, value, min, max, step, onChange }: { label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void }) {
  return (
    <label className="flex items-center justify-between gap-2">
      <span className="text-neutral-300">{label}</span>
      <input type="number" value={value} min={min} max={max} step={step}
        onChange={(e) => { const v = Number(e.target.value); if (e.target.value !== '' && v >= min && v <= max) onChange(v) }}
        className={`w-20 ${INPUT}`} />
    </label>
  )
}

function SmallNumber({ label, value, onChange }: { label: string; value: number; onChange: (v: number) => void }) {
  return (
    <label className="flex items-center gap-1 text-xs text-neutral-300">
      <input type="number" min={0} max={50} step={1} value={value} aria-label={label}
        onChange={(e) => e.target.value !== '' && Number(e.target.value) >= 0 && onChange(Number(e.target.value))}
        className={`w-12 ${INPUT}`} />
      {label}
    </label>
  )
}

// ---------- Board table ----------

/** What a leg's edge was computed from, for the edge cell's tooltip: the best ask plus the fee. */
function costTip(l: Leg): string {
  return `best ask ${price(l.ask)} + fee ${price(l.fee, 3)} = cost ${price(l.cost, 3)}`
}

/** Lean ranked table: fee, raw edge and usage live in the leg detail; one flag icon per leg. */
export function BoardTable({ legs, p, onOpen, safer, ticked, tickKey, onTick }: {
  legs: Leg[]; p: Params; onOpen: (l: Leg) => void; safer: boolean; ticked: Set<string>; tickKey: (l: Leg) => string; onTick: (l: Leg) => void
}) {
  const c = 'px-2 py-1.5'
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[13px]">
        <thead className="border-y border-neutral-800 text-left">
          <tr className="whitespace-nowrap">
            <th className={`${TH} w-8`}><span className="sr-only">Pick for the combo checker</span></th>
            <th className={`${TH} text-right`}>#</th>
            <th className={TH}>Player</th>
            <th className={TH}>Leg</th>
            <th className={TH}>Injury</th>
            <th className={`${TH} text-center`}><span className="sr-only">Flags</span><span aria-hidden>Flag</span></th>
            <th className={`${TH} text-right`}>Ask</th>
            <th className={`${TH} text-center ${p.rank_by === 'edge_adj' ? 'text-sky-400' : ''}`}>Edge adj</th>
            <th className={TH}>Streak</th>
            <th className={TH}>Last 10</th>
            <th className={`${TH} text-right`}>H/G</th>
            <th className={`${TH} text-right`} title="Comfort: average margin over the streak, 0-100">Comfort</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-neutral-800/70">
          {legs.map((l, i) => (
            <tr key={l.market_slug} tabIndex={0} onClick={() => onOpen(l)} onKeyDown={(e) => e.key === 'Enter' && onOpen(l)}
              className={`cursor-pointer hover:bg-neutral-800/50 focus:bg-sky-950/40 focus:outline-none ${l.injury === 'Out' ? 'opacity-50' : ''} ${l.best ? 'bg-emerald-950/30' : ''} ${safer && isSafer(l) ? 'bg-sky-950/50 shadow-[inset_3px_0_0_var(--color-sky-400)]' : ''}`}>
              <td className={`${c} text-center`} onClick={(e) => e.stopPropagation()}>
                <input type="checkbox" checked={ticked.has(tickKey(l))} onChange={() => onTick(l)} onKeyDown={(e) => e.stopPropagation()}
                  aria-label={`Pick ${l.player} ${l.stat} ${l.line}+ for the combo checker`} className="h-4 w-4 cursor-pointer accent-sky-500" />
              </td>
              <td className={`${c} text-right text-neutral-500`}>{i + 1}</td>
              <td className={`${c} whitespace-nowrap`}>
                <div className="flex items-center gap-2">
                  <TeamAccent abbr={l.team} />
                  <div>
                    <div className="font-medium text-neutral-100">{l.best ? '★ ' : ''}{l.player}</div>
                    <div className="text-[11px] text-neutral-500">{l.team} vs {l.opponent} · {etTime(l.kickoff)}</div>
                  </div>
                </div>
              </td>
              <td className={`${c} whitespace-nowrap font-semibold`}>{l.stat} {l.line}+{safer && isSafer(l) && <span className="ml-1.5 rounded bg-sky-950 px-1 align-middle text-[10px] font-semibold uppercase text-sky-300">Safer</span>}</td>
              <td className={`${c} whitespace-nowrap`}><Injury status={l.injury} note={l.injury_note} reserve={l.injury_reserve} /></td>
              <td className={c}><div className="flex justify-center"><FlagButton leg={l} p={p} /></div></td>
              <td className={`${c} text-right tabular-nums text-neutral-400`}>{price(l.ask)}</td>
              <td className={`${c} text-center`} title={costTip(l)}><EdgeBadge edge={l.edge_adj} /></td>
              <td className={`${c} whitespace-nowrap`}>
                <div className="font-semibold">{l.streak_label.split(' (')[0]}</div>
                <div className="text-[11px] text-neutral-500">{l.streak_season} this yr</div>
              </td>
              <td className={c}><HitSquares hits={l.last10} seasons={l.last10_seasons} size={13} /></td>
              <td className={`${c} text-right tabular-nums`}>{l.hits}/{l.games}</td>
              <td className={`${c} text-right tabular-nums`}>{l.comfort == null ? '—' : l.comfort.toFixed(0)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
