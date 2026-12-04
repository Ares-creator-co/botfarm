const MIN = 60_000
const HOUR = 3_600_000
const DAY = 86_400_000

export function relative(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return '—'
  const t = new Date(iso).getTime()
  if (Number.isNaN(t)) return '—'
  const diff = t - now
  const abs = Math.abs(diff)
  const suffix = diff >= 0 ? '' : ' ago'
  const prefix = diff >= 0 ? 'in ' : ''
  if (abs < MIN) return diff >= 0 ? 'now' : 'just now'
  if (abs < HOUR) return `${prefix}${Math.round(abs / MIN)} min${suffix}`
  if (abs < DAY) return `${prefix}${Math.round(abs / HOUR)} h${suffix}`
  if (abs < 7 * DAY) return `${prefix}${Math.round(abs / DAY)} d${suffix}`
  return new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
}

export const clock = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' }) : '—'

export const dateTime = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—'

export const minutesToLabel = (m: number) => (m >= 60 ? `${Math.round((m / 60) * 10) / 10} h` : `${m} min`)

export const dayLabel = (days: number[]) => {
  const names = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
  if (days.length === 7) return 'Every day'
  if (days.join() === '1,2,3,4,5') return 'Weekdays'
  if (days.join() === '0,6') return 'Weekends'
  if (!days.length) return 'No days'
  return days.slice().sort().map(d => names[d]).join(', ')
}

export function toLocalInput(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export const readingTime = (words: number) => `${words} word${words === 1 ? '' : 's'}`

export const wordCount = (text: string) => (text.trim() ? text.trim().split(/\s+/).length : 0)

export const isEmail = (value: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim())
