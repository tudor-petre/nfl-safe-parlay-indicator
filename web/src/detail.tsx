// Leg detail, ported from the NBA app's web/src/detail.tsx with plain styling. NFL: game-by-game
// history from the team grids (no box score), with usage and the season of each game.
import { useEffect, useState } from 'react'
import { api, type GameRow, type LegDetail, type Params } from './api'
import { etDateTime, price, qty, shortDate, signed } from './format'
import { flagExplanations } from './flags'
import { Button, Card, EdgeBadge, FlagList, HitSquares, Injury, PriceSource, Tabs, TeamAccent, TH } from './ui'

const USAGE_LABEL: Record<string, string> = {
  'PASS YDS': 'Att', 'PASS TD': 'Att', COMP: 'Att', INT: 'Att', ATT: 'Att', 'RUSH YDS': 'Car', CAR: 'Car',
  'REC YDS': 'Tgt', REC: 'Tgt', 'SCRIM YDS': 'Car+Tgt',
}

export function LegDetailView({ boardId, slug, p, onBack }: { boardId: string; slug: string; p: Params; onBack: () => void }) {
  const [d, setD] = useState<LegDetail | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [tab, setTab] = useState<'games' | 'rules'>('games')
  const [note, setNote] = useState<{ text: string; ok: boolean } | null>(null)
  const [logging, setLogging] = useState(false)

  useEffect(() => {
    api.leg(boardId, slug, p).then(setD).catch((e) => setErr(String(e)))
  }, [boardId, slug, p])

  if (err) return <Card className="p-6 text-center text-red-300">Couldn't load this leg: {err}<div className="mt-3"><Button onClick={onBack}>← Back to board</Button></div></Card>
  if (!d) return <Card className="p-6 text-center text-neutral-400"><span role="status">Loading leg and its order book…</span></Card>

  const l = d.leg
  const flags = flagExplanations(l, p)
  return (
    <div className="space-y-3">
      <Card className="p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <Button onClick={onBack}>← Board</Button>
          <div className="text-center">
            <div className="flex items-center justify-center gap-2 text-lg font-semibold"><TeamAccent abbr={l.team} className="h-6" />{l.player} <span className="text-sm font-normal text-neutral-400">{l.team} vs {l.opponent}</span></div>
            <div className="text-3xl font-bold">{l.stat} {l.line}+</div>
            <div className="mt-1"><EdgeBadge edge={l.edge_adj} big /> <span className="text-xs text-neutral-400">edge (adj), points</span></div>
          </div>
          <div className="flex flex-col items-end gap-2">
            <Button primary disabled={logging} onClick={() => {
              setLogging(true)
              api.logPick(boardId, slug, p)
                .then((r) => setNote({ text: r.message, ok: r.logged }))
                .catch((e) => setNote({ text: `Couldn't log: ${e}`, ok: false }))
                .finally(() => setLogging(false))
            }} title="Save this leg as it is now: price (book fill or event ask) with fee, p, edges, streak, flags, injury">
              {logging ? 'Logging…' : '☆ Log pick'}
            </Button>
            {note && <span role="status" className={`max-w-60 text-right text-xs ${note.ok ? 'text-emerald-400' : 'text-neutral-400'}`}>{note.text}</span>}
            <a href={l.market_url} target="_blank" rel="noreferrer" className="text-sm font-medium text-sky-400 underline">Open on Polymarket US ↗</a>
          </div>
        </div>
        <div className="mt-3 flex flex-wrap justify-center gap-x-5 gap-y-1 text-sm text-neutral-300">
          <span>{etDateTime(l.kickoff)} ET</span>
          <span>Injury: <Injury status={l.injury} note={l.injury_note} reserve={l.injury_reserve} />{l.injury_note ? ` — ${l.injury_note}` : ''}</span>
          <span>If he doesn't play: <b>{l.dnp_rule === 'LFMP' ? 'no snap → last fair market price' : 'see rules'}</b></span>
        </div>
      </Card>

      <div className="grid gap-3 lg:grid-cols-[360px_minmax(0,1fr)]">
        <div className="space-y-3">
          <Card title={<span className="flex items-center justify-between">Price (YES) <PriceSource source={l.price_source} /></span>}>
            <dl className="grid grid-cols-2 gap-2 p-3 text-sm">
              <Field k="Event best ask" v={price(l.ask)} />
              <Field k="Bid" v={price(l.bid)} />
              <Field k={`Fill for $${p.stake}`} v={l.price_source === 'book' ? price(l.fill_price, 3) : '—'} />
              <Field k="Fee" v={price(l.fee, 3)} />
              <Field k="Cost (price + fee)" v={price(l.cost, 3)} />
              <Field k="Spread" v={price(l.spread)} />
            </dl>
            {l.price_source === 'book' && l.fill_contracts != null && !l.thin && (
              <p className="px-3 pb-3 text-xs text-neutral-400">${p.stake} buys {l.fill_contracts.toFixed(2)} contracts at an average {price(l.fill_price, 4)}.</p>
            )}
            {l.thin && <p className="px-3 pb-3 text-xs text-amber-300">Thin: the whole ask book fills only ${(l.fillable ?? 0).toFixed(2)} of your ${p.stake}. Edge is at that fill.</p>}
            {l.unpriced && <p className="px-3 pb-3 text-xs text-red-300">The order book has no asks: nothing to buy.</p>}
            {l.book_error && <p className="px-3 pb-3 text-xs text-red-300">Order book unavailable ({l.book_error}): fee and edge use the event's best ask.</p>}
          </Card>
          <Card title="Flags">
            <div className="p-3 text-[13px]">{flags.length ? <FlagList items={flags} /> : <p className="text-neutral-400">No flags on this leg.</p>}</div>
          </Card>
          <Depth d={d} ask={l.ask} />
          <Card title={`${l.stat} minus the line, per game`}><div className="p-3"><Chart games={d.games} line={l.line} /></div></Card>
          <Card title="Leg numbers">
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 p-3 text-sm">
              <Field k="p (adj)" v={l.p_adj == null ? '—' : `${(l.p_adj * 100).toFixed(1)}%`} />
              <Field k="p (raw)" v={l.p_raw == null ? '—' : `${(l.p_raw * 100).toFixed(0)}%`} />
              <Field k="Edge (raw)" v={l.edge_raw == null ? '—' : `${signed(l.edge_raw * 100)} pp`} />
              <Field k="Streak" v={l.streak_label} />
              <Field k="Hits / games" v={`${l.hits}/${l.games}`} />
              <Field k="Games missed (window)" v={String(l.games_missed)} />
              <Field k="Comfort" v={l.comfort == null ? '—' : l.comfort.toFixed(0)} />
              <Field k="Near misses" v={String(l.near_misses)} />
              <Field k="Min margin" v={l.min_margin == null ? '—' : String(l.min_margin)} />
              <Field k="Avg margin" v={l.avg_margin == null ? '—' : l.avg_margin.toFixed(1)} />
              <Field k="Std (window)" v={l.std == null ? '—' : l.std.toFixed(1)} />
              <Field k="Usage (last 3 / window)" v={l.usage_ratio == null ? '—' : l.usage_ratio.toFixed(2)} />
              <Field k="Statz projection" v={l.projection == null ? '—' : `${l.projection.toFixed(1)} (${signed(l.proj_margin)})`} />
              <Field k="Match" v={l.match_method} />
            </dl>
            {l.team_mismatch && <p className="px-3 pb-3 text-xs text-amber-300">Team check: Polymarket lists {l.team}, Statz has {l.statz_team}.</p>}
          </Card>
        </div>

        <Card className="min-w-0">
          <Tabs value={tab} onChange={setTab} tabs={[{ id: 'games', label: `Games played (${d.games.length})` }, { id: 'rules', label: 'Market rules' }]} />
          {tab === 'games' ? (
            <>
              <div className="px-3 pt-3"><HitSquares hits={l.last10} seasons={l.last10_seasons} /></div>
              <GameTable games={d.games} stat={l.stat} />
            </>
          ) : (
            <p className="whitespace-pre-line p-4 text-sm leading-6">{d.rules_text}</p>
          )}
        </Card>
      </div>
    </div>
  )
}

const Field = ({ k, v }: { k: string; v: string }) => (
  <div className="flex justify-between border-b border-neutral-800 py-0.5"><dt className="text-neutral-400">{k}</dt><dd className="font-medium tabular-nums">{v}</dd></div>
)

function Depth({ d, ask }: { d: LegDetail; ask: number }) {
  return (
    <Card title="Order depth (YES)">
      <div className="p-3">
        {d.depth_error ? <p className="text-sm text-red-300">Order book unavailable: {d.depth_error}</p> : !d.depth ? null : (
          <>
            {d.depth.asks.length > 0 && Math.abs(d.depth.asks[0][0] - ask) > 1e-9 && (
              <p className="mb-2 text-xs text-amber-300">The best ask is now {d.depth.asks[0][0].toFixed(2)} (the event showed {ask.toFixed(2)} at this refresh).</p>
            )}
            <div className="grid grid-cols-2 gap-3 text-sm">
              <Side title="Asks (buy YES)" rows={d.depth.asks} />
              <Side title="Bids" rows={d.depth.bids} />
            </div>
          </>
        )}
      </div>
    </Card>
  )
}

function Side({ title, rows }: { title: string; rows: [number, number][] }) {
  return (
    <div>
      <div className="mb-1 text-xs text-neutral-400">{title}</div>
      {rows.length === 0 ? <div className="text-neutral-500">none</div> : (
        <table className="w-full tabular-nums"><tbody>
          {rows.map(([px, size]) => <tr key={px}><td>{px.toFixed(2)}</td><td className="text-right text-neutral-300">{qty(size)}</td></tr>)}
        </tbody></table>
      )}
    </div>
  )
}

/** Bars of stat − line per game, oldest left -> newest right; green at or above the line, red below. */
function Chart({ games, line }: { games: GameRow[]; line: number }) {
  const g = [...games].reverse()
  if (g.length === 0) return <p className="text-sm text-neutral-400">No games played in the window.</p>
  const diffs = g.map((x) => x.value - line)
  const top = Math.max(1, ...diffs), bottom = Math.min(-1, ...diffs)
  const H = 120, W = 300, bw = W / g.length
  const y = (v: number) => ((top - v) / (top - bottom)) * H
  return (
    <figure>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ height: H }} role="img"
        aria-label={`${g.length} games: ${diffs.filter((d) => d >= 0).length} at or above the line`}>
        {diffs.map((v, i) => (
          <rect key={i} x={i * bw + 1} width={Math.max(1, bw - 2)} y={Math.min(y(v), y(0))} height={Math.max(1, Math.abs(y(v) - y(0)))}
            className={v >= 0 ? 'fill-emerald-500' : 'fill-red-500'}><title>{`${g[i].date}: ${g[i].value} (${v >= 0 ? '+' : ''}${v})`}</title></rect>
        ))}
        <line x1="0" x2={W} y1={y(0)} y2={y(0)} className="stroke-neutral-300" strokeDasharray="4 3" />
      </svg>
      <figcaption className="flex justify-between text-xs text-neutral-400"><span>{shortDate(g[0].date)}</span><span>line {line}</span><span>{shortDate(g[g.length - 1].date)}</span></figcaption>
    </figure>
  )
}

function GameTable({ games, stat }: { games: GameRow[]; stat: string }) {
  const usage = USAGE_LABEL[stat]
  return (
    <table className="m-3 w-[calc(100%-1.5rem)] text-sm tabular-nums">
      <thead className="border-b border-neutral-800 text-left">
        <tr><th className={TH}>Date</th><th className={TH}>Season</th><th className={`${TH} text-right`}>{stat}</th>{usage && <th className={`${TH} text-right`}>{usage}</th>}<th className={`${TH} text-right`}>Hit</th></tr>
      </thead>
      <tbody>
        {games.map((g) => (
          <tr key={g.date} className="border-t border-neutral-800/70">
            <td className="px-1.5 py-1">{shortDate(g.date)}</td>
            <td className="px-1.5 text-neutral-400">{g.season}</td>
            <td className="text-right font-medium">{g.value}</td>
            {usage && <td className="text-right text-neutral-300">{g.usage ?? '—'}</td>}
            <td className={`text-right font-semibold ${g.hit ? 'text-emerald-400' : 'text-red-400'}`}>{g.hit ? 'hit' : 'miss'}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
