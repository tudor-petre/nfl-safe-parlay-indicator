// Shared components, ported from the NBA app's web/src/ui.tsx. Dark theme, ESPN-like structure (card
// sections, small uppercase table headers, light dividers), no logos or branding.
import type { ReactNode } from 'react'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { Leg, Params } from './api'
import { FLAG_COLOR, flagExplanations, flagLevel, type Explanation } from './flags'
import { teamColors } from './teams'

export function Card({ title, right, children, className = '' }: { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-lg border border-neutral-800 bg-neutral-900 ${className}`}>
      {title != null && (
        <div className="flex items-center justify-between gap-2 border-b border-neutral-800 px-4 py-3">
          <h2 className="text-[15px] font-semibold text-neutral-100">{title}</h2>
          {right}
        </div>
      )}
      {children}
    </section>
  )
}

/** Small uppercase column header, as in the reference tables. */
export const TH = 'px-1.5 py-2 text-[11px] font-semibold uppercase tracking-wide text-neutral-400'

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: ReactNode }[]; value: T; onChange: (t: T) => void }) {
  return (
    <div role="tablist" className="flex border-b border-neutral-800">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
          className={`press -mb-px border-b-2 px-4 py-2.5 text-sm font-semibold ${value === t.id ? 'border-sky-400 text-neutral-50' : 'border-transparent text-neutral-400 hover:text-neutral-200'}`}>
          {t.label}
        </button>
      ))}
    </div>
  )
}

export function Pills<T extends string>({ options, value, onChange }: { options: { id: T; label: ReactNode }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="inline-flex rounded-full border border-neutral-700 p-0.5" role="group">
      {options.map((o) => (
        <button key={o.id} aria-pressed={value === o.id} onClick={() => onChange(o.id)}
          className={`press rounded-full px-3 py-1 text-[13px] font-medium ${value === o.id ? 'bg-neutral-100 text-neutral-900' : 'text-neutral-300 hover:bg-neutral-800'}`}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

/** A multi-select row of toggle chips (stats, injury statuses, filters to hide). */
export function ToggleChips({ options, selected, onChange }: { options: { id: string; label: string }[]; selected: string[]; onChange: (v: string[]) => void }) {
  const flip = (id: string) => onChange(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id])
  return (
    <div className="flex flex-wrap gap-1.5">
      {options.map((o) => (
        <button key={o.id} aria-pressed={selected.includes(o.id)} onClick={() => flip(o.id)}
          className={`press rounded-full border px-2.5 py-0.5 text-xs ${selected.includes(o.id) ? 'border-neutral-100 bg-neutral-100 text-neutral-900' : 'border-neutral-700 text-neutral-300 hover:bg-neutral-800'}`}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

/** Edge background on a continuous scale: green from dim (0) to saturated (+20 pts and up), red from dim
 *  (0) to deep (−10 and below). Lightness stays ≤ 0.5 so the white signed number stays readable. */
export function edgeColor(points: number): string {
  const up = points >= 0
  const t = Math.min(Math.abs(points) / (up ? 20 : 10), 1)
  return `oklch(${(0.25 + 0.28 * t).toFixed(3)} ${(0.03 + 0.16 * t).toFixed(3)} ${up ? 150 : 25})`
}

/** Edge in percentage points; the sign is always written, colour only reinforces it. */
export function EdgeBadge({ edge, big = false }: { edge: number | null; big?: boolean }) {
  const p = edge == null ? null : edge * 100
  return (
    <span style={p == null ? undefined : { backgroundColor: edgeColor(p) }}
      className={`inline-block rounded px-1.5 font-semibold tabular-nums ${p == null ? 'bg-neutral-800 text-neutral-400' : 'text-white'} ${big ? 'py-1 text-3xl' : 'text-[13px]'}`}>
      {p == null ? '—' : `${p >= 0 ? '+' : '−'}${Math.abs(p).toFixed(1)}`}
    </span>
  )
}

/** Team colour accent: a two-tone stripe (primary over secondary), so dark primaries still show. */
export function TeamAccent({ abbr, className = 'h-8' }: { abbr: string; className?: string }) {
  const [a, b] = teamColors(abbr)
  return <span aria-hidden className={`inline-block w-1 shrink-0 rounded-full ${className}`} style={{ background: `linear-gradient(${a} 0 55%, ${b} 55% 100%)` }} />
}

export function FlagIcon({ className = '' }: { className?: string }) {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden className={className}>
      <path d="M3 1.5v13" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
      <path d="M3.8 2.2h8.7l-2 3.3 2 3.3H3.8z" fill="currentColor" />
    </svg>
  )
}

export function FlagList({ items }: { items: Explanation[] }) {
  return (
    <ul className="space-y-2">
      {items.map((x) => (
        <li key={x.label} className="flex gap-2">
          <FlagIcon className={`mt-0.5 shrink-0 ${FLAG_COLOR[x.tone]}`} />
          <span><b className="text-neutral-100">{x.label}.</b> <span className="text-neutral-300">{x.text}</span></span>
        </li>
      ))}
    </ul>
  )
}

/** One flag icon per leg, coloured by its most serious flag; click opens the explanations. */
export function FlagButton({ leg, p }: { leg: Leg; p: Params }) {
  const level = flagLevel(leg)
  const btn = useRef<HTMLButtonElement>(null)
  const pop = useRef<HTMLDivElement>(null)
  const [rect, setRect] = useState<DOMRect | null>(null)

  // The board re-ranks while books are read: keep an open popover on its row (setRect only on a move).
  useLayoutEffect(() => {
    if (!rect || !btn.current) return
    const r = btn.current.getBoundingClientRect()
    if (r.top !== rect.top || r.left !== rect.left) setRect(r)
  })

  useEffect(() => {
    if (!rect) return
    const close = () => setRect(null)
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') { close(); btn.current?.focus() } }
    const onDown = (e: PointerEvent) => {
      if (!pop.current?.contains(e.target as Node) && !btn.current?.contains(e.target as Node)) close()
    }
    window.addEventListener('keydown', onKey)
    window.addEventListener('pointerdown', onDown)
    window.addEventListener('scroll', close, true)
    window.addEventListener('resize', close)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('pointerdown', onDown)
      window.removeEventListener('scroll', close, true)
      window.removeEventListener('resize', close)
    }
  }, [rect])

  if (!level) return null
  const items = flagExplanations(leg, p)
  const W = 288
  const up = rect != null && window.innerHeight - rect.bottom < 260  // not enough room below: open upward
  const left = rect ? Math.max(8, Math.min(rect.left - 12, window.innerWidth - W - 8)) : 0
  return (
    <>
      <button ref={btn} aria-label={`Flags: ${items.map((x) => x.label).join(', ')}`} aria-expanded={rect != null}
        onClick={(e) => { e.stopPropagation(); setRect(rect ? null : e.currentTarget.getBoundingClientRect()) }}
        onKeyDown={(e) => e.stopPropagation()}
        className={`press flex h-7 w-7 items-center justify-center rounded-full hover:bg-neutral-800 ${FLAG_COLOR[level]}`}>
        <FlagIcon />
      </button>
      {rect && createPortal(
        <div ref={pop} role="dialog" aria-label="Flags on this leg" onClick={(e) => e.stopPropagation()}
          className="pop fixed z-50 rounded-lg border border-neutral-700 bg-neutral-900 p-3 text-[13px] leading-snug shadow-xl shadow-black/50"
          style={{ ...(up ? { bottom: window.innerHeight - rect.top + 6 } : { top: rect.bottom + 6 }), left, width: W,
            transformOrigin: `${rect.left + rect.width / 2 - left}px ${up ? 'bottom' : 'top'}` }}>
          <FlagList items={items} />
        </div>,
        document.body,
      )}
    </>
  )
}

/** Where a leg's price comes from: the order book (fill for the stake) or the event's best ask. */
export function PriceSource({ source }: { source: 'book' | 'event' }) {
  return source === 'book'
    ? <span title="Price from the order book: average fill for your stake" className="rounded bg-sky-950 px-1 text-[10px] font-semibold uppercase text-sky-300">book</span>
    : <span title="Price is the event's best ask; the order book hasn't been read (yet)" className="rounded bg-neutral-800 px-1 text-[10px] font-semibold uppercase text-neutral-400">event</span>
}

/** Hit/miss squares, oldest left -> newest right; a gap marks the season break. */
export function HitSquares({ hits, seasons, size = 14 }: { hits: boolean[]; seasons?: number[]; size?: number }) {
  const h = [...hits].reverse()
  const s = seasons ? [...seasons].reverse() : []
  return (
    <span className="inline-flex items-center gap-px" aria-label={`last ${h.length} games, oldest first: ${h.map((x) => (x ? 'hit' : 'miss')).join(', ')}`}>
      {h.map((x, i) => (
        <span key={i} className="inline-flex items-center gap-px">
          {i > 0 && s.length > 0 && s[i] !== s[i - 1] && <span title="season break" className="mx-0.5 h-3 w-px bg-neutral-400" />}
          <span className={`inline-flex items-center justify-center rounded-[2px] font-bold text-neutral-950 ${x ? 'bg-emerald-500' : 'bg-red-500'}`}
            style={{ width: size, height: size, fontSize: Math.max(7, size * 0.62) }}>{x ? 'H' : 'M'}</span>
        </span>
      ))}
    </span>
  )
}

const INJ: Record<string, string> = { Healthy: 'text-emerald-400', Questionable: 'text-amber-300', Doubtful: 'text-orange-400', Out: 'text-red-400' }

export function Injury({ status, note, reserve }: { status: string; note?: string; reserve?: boolean }) {
  return <span title={note || status} className={`font-medium ${reserve ? 'text-red-400' : INJ[status] ?? 'text-neutral-200'}`}>{status}</span>
}

export function Chip({ children, tone = 'mute' }: { children: ReactNode; tone?: 'mute' | 'warn' | 'bad' | 'good' }) {
  const tones = {
    mute: 'bg-neutral-800 text-neutral-300',
    warn: 'bg-amber-950 text-amber-300',
    bad: 'bg-red-950 text-red-300',
    good: 'bg-emerald-950 text-emerald-300',
  }
  return <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${tones[tone]}`}>{children}</span>
}

export function Button({ children, onClick, primary = false, disabled, title }: { children: ReactNode; onClick?: () => void; primary?: boolean; disabled?: boolean; title?: string }) {
  return (
    <button title={title} disabled={disabled} onClick={onClick}
      className={`press rounded-full px-4 py-1.5 text-sm font-semibold disabled:opacity-50 ${primary ? 'bg-sky-500 text-neutral-950 hover:bg-sky-400' : 'border border-neutral-700 text-neutral-200 hover:bg-neutral-800'}`}>
      {children}
    </button>
  )
}

/** Round icon button for the game-day arrows. */
export function ArrowButton({ dir, onClick, disabled, label }: { dir: 'left' | 'right'; onClick: () => void; disabled?: boolean; label: string }) {
  return (
    <button aria-label={label} title={label} disabled={disabled} onClick={onClick}
      className="press flex h-8 w-8 items-center justify-center rounded-full text-sky-400 hover:bg-neutral-800 disabled:text-neutral-700 disabled:hover:bg-transparent">
      <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        {dir === 'left' ? <path d="M9 2 4 7l5 5" /> : <path d="M5 2l5 5-5 5" />}
      </svg>
    </button>
  )
}

export function Progress({ children }: { children: ReactNode }) {
  return <span role="status" className="text-sm text-neutral-400">{children}</span>
}

export function Banner({ children, tone }: { children: ReactNode; tone: 'bad' | 'warn' }) {
  return <div role="alert" className={`rounded-lg border px-4 py-2 text-sm ${tone === 'bad' ? 'border-red-900 bg-red-950/60 text-red-200' : 'border-amber-900 bg-amber-950/60 text-amber-200'}`}>{children}</div>
}
