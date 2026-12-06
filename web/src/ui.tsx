// Shared components, ported from the NBA app's web/src/ui.tsx with plain styling (Tailwind defaults).
import type { ReactNode } from 'react'

export function Card({ title, children, className = '' }: { title?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded border border-gray-300 bg-white ${className}`}>
      {title != null && <h2 className="border-b border-gray-200 px-4 py-2 font-semibold">{title}</h2>}
      {children}
    </section>
  )
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: ReactNode }[]; value: T; onChange: (t: T) => void }) {
  return (
    <div role="tablist" className="flex border-b border-gray-300">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
          className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${value === t.id ? 'border-blue-700 text-blue-800' : 'border-transparent text-gray-600 hover:text-gray-900'}`}>
          {t.label}
        </button>
      ))}
    </div>
  )
}

export function Pills<T extends string>({ options, value, onChange }: { options: { id: T; label: ReactNode }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="inline-flex overflow-hidden rounded border border-gray-300" role="group">
      {options.map((o) => (
        <button key={o.id} aria-pressed={value === o.id} onClick={() => onChange(o.id)}
          className={`px-3 py-1 text-sm ${value === o.id ? 'bg-gray-800 text-white' : 'bg-white text-gray-800 hover:bg-gray-100'}`}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

/** A multi-select row of toggle chips (days, stats, injury statuses, filters to hide). */
export function ToggleChips({ options, selected, onChange }: { options: { id: string; label: string }[]; selected: string[]; onChange: (v: string[]) => void }) {
  const flip = (id: string) => onChange(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id])
  return (
    <div className="flex flex-wrap gap-1.5">
      {options.map((o) => (
        <button key={o.id} aria-pressed={selected.includes(o.id)} onClick={() => flip(o.id)}
          className={`rounded border px-2 py-0.5 text-xs ${selected.includes(o.id) ? 'border-gray-800 bg-gray-800 text-white' : 'border-gray-300 bg-white text-gray-800 hover:bg-gray-100'}`}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

/** Edge in percentage points, coloured by sign and size (text, not colour alone, carries the value). */
export function EdgeBadge({ edge, big = false }: { edge: number | null; big?: boolean }) {
  const p = edge == null ? null : edge * 100
  const tone = p == null ? 'bg-gray-100 text-gray-500' : p >= 5 ? 'bg-green-700 text-white' : p >= 0 ? 'bg-green-100 text-green-900' : 'bg-red-100 text-red-900'
  return (
    <span className={`inline-block rounded px-1.5 font-semibold tabular-nums ${tone} ${big ? 'py-1 text-2xl' : 'text-sm'}`}>
      {p == null ? '—' : `${p >= 0 ? '+' : '−'}${Math.abs(p).toFixed(1)}`}
    </span>
  )
}

/** Where a leg's price comes from: the order book (fill for the stake) or the event's best ask. */
export function PriceSource({ source }: { source: 'book' | 'event' }) {
  return source === 'book'
    ? <span title="Price from the order book: average fill for your stake" className="rounded bg-blue-100 px-1 text-[11px] font-semibold text-blue-900">book</span>
    : <span title="Price is the event's best ask; the order book hasn't been read (yet)" className="rounded bg-gray-200 px-1 text-[11px] font-semibold text-gray-700">event</span>
}

/** Hit/miss squares, oldest left -> newest right; a gap marks the season break. */
export function HitSquares({ hits, seasons, size = 14 }: { hits: boolean[]; seasons?: number[]; size?: number }) {
  const h = [...hits].reverse()
  const s = seasons ? [...seasons].reverse() : []
  return (
    <span className="inline-flex items-center gap-[2px]" aria-label={`last ${h.length} games, oldest first: ${h.map((x) => (x ? 'hit' : 'miss')).join(', ')}`}>
      {h.map((x, i) => (
        <span key={i} className="inline-flex items-center gap-[2px]">
          {i > 0 && s.length > 0 && s[i] !== s[i - 1] && <span title="season break" className="mx-0.5 h-3 w-px bg-gray-500" />}
          <span className={`inline-flex items-center justify-center rounded-sm font-bold text-white ${x ? 'bg-green-600' : 'bg-red-600'}`}
            style={{ width: size, height: size, fontSize: Math.max(8, size * 0.6) }}>{x ? 'H' : 'M'}</span>
        </span>
      ))}
    </span>
  )
}

const INJ: Record<string, string> = { Healthy: 'text-green-800', Questionable: 'text-amber-700', Doubtful: 'text-orange-700', Out: 'text-red-700' }

export function Injury({ status, note, reserve }: { status: string; note?: string; reserve?: boolean }) {
  return <span title={note || status} className={`text-sm font-medium ${reserve ? 'text-red-700' : INJ[status] ?? 'text-gray-800'}`}>{status}</span>
}

export function Chip({ children, tone = 'mute' }: { children: ReactNode; tone?: 'mute' | 'warn' | 'bad' | 'good' }) {
  const tones = { mute: 'bg-gray-100 text-gray-700', warn: 'bg-amber-100 text-amber-900', bad: 'bg-red-100 text-red-900', good: 'bg-green-100 text-green-900' }
  return <span className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs font-medium ${tones[tone]}`}>{children}</span>
}

export function Button({ children, onClick, primary = false, disabled, title }: { children: ReactNode; onClick?: () => void; primary?: boolean; disabled?: boolean; title?: string }) {
  return (
    <button title={title} disabled={disabled} onClick={onClick}
      className={`rounded border px-3 py-1.5 text-sm font-medium disabled:opacity-50 ${primary ? 'border-blue-800 bg-blue-700 text-white hover:bg-blue-800' : 'border-gray-300 bg-white text-gray-800 hover:bg-gray-100'}`}>
      {children}
    </button>
  )
}

export function Progress({ children }: { children: ReactNode }) {
  return <span role="status" className="text-sm text-gray-600">{children}</span>
}

export function Banner({ children, tone }: { children: ReactNode; tone: 'bad' | 'warn' }) {
  return <div role="alert" className={`rounded border px-4 py-2 text-sm ${tone === 'bad' ? 'border-red-300 bg-red-50 text-red-900' : 'border-amber-300 bg-amber-50 text-amber-900'}`}>{children}</div>
}
