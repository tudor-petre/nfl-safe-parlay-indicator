// Shared components, ported from the NBA app's web/src/ui.tsx. Dark theme, ESPN-like structure (card
// sections, small uppercase table headers, light dividers), no logos or branding.
import type { ReactNode } from 'react'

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

/** Edge in percentage points; the sign is always written, colour only reinforces it. */
export function EdgeBadge({ edge, big = false }: { edge: number | null; big?: boolean }) {
  const p = edge == null ? null : edge * 100
  const tone = p == null ? 'bg-neutral-800 text-neutral-400' : p >= 5 ? 'bg-emerald-600 text-white' : p >= 0 ? 'bg-emerald-950 text-emerald-300' : 'bg-red-950 text-red-300'
  return (
    <span className={`inline-block rounded px-1.5 font-semibold tabular-nums ${tone} ${big ? 'py-1 text-2xl' : 'text-[13px]'}`}>
      {p == null ? '—' : `${p >= 0 ? '+' : '−'}${Math.abs(p).toFixed(1)}`}
    </span>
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
