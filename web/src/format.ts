const ET = 'America/New_York'

export const etTime = (iso: string) =>
  new Date(iso).toLocaleTimeString('en-US', { timeZone: ET, hour: 'numeric', minute: '2-digit' })
export const etDay = (iso: string) =>
  new Date(iso).toLocaleDateString('en-US', { timeZone: ET, weekday: 'short', month: 'short', day: 'numeric' })
export const etDateTime = (iso: string) => `${etDay(iso)} · ${etTime(iso)}`
export const shortDate = (ymd: string) =>
  new Date(`${ymd}T12:00:00Z`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' })

export const price = (x: number | null | undefined, d = 2) => (x == null ? '—' : x.toFixed(d))
export const pct = (x: number | null | undefined, d = 1) => (x == null ? '—' : `${(x * 100).toFixed(d)}%`)
export const pp = (x: number | null | undefined) => (x == null ? '—' : `${x >= 0 ? '+' : '−'}${Math.abs(x * 100).toFixed(1)}`)
export const signed = (x: number | null | undefined, d = 1) => (x == null ? '—' : `${x >= 0 ? '+' : '−'}${Math.abs(x).toFixed(d)}`)

/** Contracts: whole numbers with separators; fractional sizes keep 2 decimals, never round to 0. */
export const qty = (x: number) =>
  x.toLocaleString('en-US', { minimumFractionDigits: Number.isInteger(x) ? 0 : 2, maximumFractionDigits: 2 })

/** New York calendar date of an instant, as YYYY-MM-DD (the API's game-day key). */
export const etDate = (iso: string | Date) => new Date(iso).toLocaleDateString('en-CA', { timeZone: ET })
export const todayET = () => etDate(new Date())
export const longDate = (ymd: string) =>
  new Date(`${ymd}T12:00:00Z`).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric', timeZone: 'UTC' })
export const money = (x: number) => `${x < 0 ? '−' : '+'}$${Math.abs(x).toFixed(2)}`
