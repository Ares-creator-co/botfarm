import {
  createContext, useCallback, useContext, useEffect, useId, useMemo, useRef, useState,
  type ReactNode,
} from 'react'

/* ---------------------------------- icons --------------------------------- */

const PATHS: Record<string, ReactNode> = {
  dashboard: <><rect x="3" y="3" width="7" height="9" rx="2" /><rect x="14" y="3" width="7" height="5" rx="2" /><rect x="14" y="12" width="7" height="9" rx="2" /><rect x="3" y="16" width="7" height="5" rx="2" /></>,
  inbox: <><path d="M3 13h5l1.5 2.5h5L16 13h5" /><path d="M5 4h14l2 9v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-5z" /></>,
  mail: <><rect x="2.5" y="5" width="19" height="14" rx="2.5" /><path d="m3.5 7 8.5 6 8.5-6" /></>,
  megaphone: <><path d="M3 11v2a1 1 0 0 0 1 1h2l9 4V6L6 10H4a1 1 0 0 0-1 1Z" /><path d="M18 9a3 3 0 0 1 0 6" /><path d="M7 14v4a1 1 0 0 0 1 1h1a1 1 0 0 0 1-1v-3" /></>,
  quote: <><path d="M9 6H6a3 3 0 0 0-3 3v3a3 3 0 0 0 3 3h1a5 5 0 0 1-3 3" /><path d="M20 6h-3a3 3 0 0 0-3 3v3a3 3 0 0 0 3 3h1a5 5 0 0 1-3 3" /></>,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3.5 2" /></>,
  queue: <><path d="M4 6h16" /><path d="M4 12h10" /><path d="M4 18h13" /><circle cx="19" cy="12" r="1.6" /></>,
  activity: <><path d="M3 12h4l2.5-7 4 14 2.5-7h5" /></>,
  settings: <><circle cx="12" cy="12" r="3" /><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1" /></>,
  plus: <><path d="M12 5v14M5 12h14" /></>,
  search: <><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></>,
  star: <><path d="m12 3 2.7 5.8 6.3.8-4.6 4.4 1.2 6.2L12 17.3 6.4 20.2l1.2-6.2L3 9.6l6.3-.8Z" /></>,
  play: <><path d="M7 4.5v15l13-7.5Z" /></>,
  check: <><path d="m4 12.5 5.5 5.5L20 6.5" /></>,
  x: <><path d="M6 6l12 12M18 6 6 18" /></>,
  copy: <><rect x="9" y="9" width="12" height="12" rx="2" /><path d="M15 5.5A2.5 2.5 0 0 0 12.5 3H5.5A2.5 2.5 0 0 0 3 5.5v7A2.5 2.5 0 0 0 5.5 15" /></>,
  trash: <><path d="M4 7h16" /><path d="M9 7V4.5h6V7" /><path d="M6 7l1 13h10l1-13" /><path d="M10 11v6M14 11v6" /></>,
  edit: <><path d="M4 20h4l11-11-4-4L4 16Z" /><path d="m14 5 4 4" /></>,
  pause: <><rect x="6" y="5" width="4" height="14" rx="1" /><rect x="14" y="5" width="4" height="14" rx="1" /></>,
  link: <><path d="M10 13a5 5 0 0 0 7 0l2-2a5 5 0 0 0-7-7l-1 1" /><path d="M14 11a5 5 0 0 0-7 0l-2 2a5 5 0 0 0 7 7l1-1" /></>,
  users: <><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20a6.5 6.5 0 0 1 13 0" /><path d="M16 5.5a3.5 3.5 0 0 1 0 7" /><path d="M18 20a6.5 6.5 0 0 0-2-4.7" /></>,
  refresh: <><path d="M20 11a8 8 0 1 0-2.3 6" /><path d="M20 4v7h-7" /></>,
  download: <><path d="M12 4v11" /><path d="m7 11 5 5 5-5" /><path d="M4 20h16" /></>,
  upload: <><path d="M12 20V9" /><path d="m7 13 5-5 5 5" /><path d="M4 4h16" /></>,
  folder: <><path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z" /></>,
  shield: <><path d="M12 3 5 6v6c0 4.4 3 7.5 7 9 4-1.5 7-4.6 7-9V6Z" /></>,
  key: <><circle cx="8" cy="8" r="4.5" /><path d="m11.2 11.2 8.3 8.3" /><path d="m16 16 2.5-2.5M18.5 18.5 21 16" /></>,
  bolt: <><path d="M13 2 4 14h6l-1 8 9-12h-6Z" /></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2.5" /><path d="M3 10h18M8 3v4M16 3v4" /></>,
  chevron: <><path d="m9 6 6 6-6 6" /></>,
  back: <><path d="m15 6-6 6 6 6" /></>,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5 19 19M19 5l-1.5 1.5M6.5 17.5 5 19" /></>,
  moon: <><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z" /></>,
  flask: <><path d="M9 3h6" /><path d="M10 3v6L5 19a2 2 0 0 0 1.8 2h10.4A2 2 0 0 0 19 19l-5-10V3" /><path d="M7.5 14h9" /></>,
  dot: <><circle cx="12" cy="12" r="5" /></>,
}

export function Icon({ name, size = 18, className = '' }: { name: string; size?: number; className?: string }) {
  return (
    <svg
      className={`icon ${className}`}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.7}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {PATHS[name] ?? PATHS.dot}
    </svg>
  )
}

/* --------------------------------- buttons -------------------------------- */

type BtnVariant = 'primary' | 'ghost' | 'soft' | 'danger' | 'success'
interface BtnProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: BtnVariant
  icon?: string
  size?: 'sm' | 'md'
  block?: boolean
}

export function Button({ variant = 'soft', icon, size = 'md', block, children, className = '', ...rest }: BtnProps) {
  return (
    <button className={`btn ${variant} ${size} ${block ? 'block' : ''} ${className}`} {...rest}>
      {icon && <Icon name={icon} size={size === 'sm' ? 15 : 17} />}
      {children}
    </button>
  )
}

export function IconButton({ icon, label, variant = 'ghost', ...rest }: BtnProps & { icon: string; label: string }) {
  return (
    <button className={`icon-btn ${variant}`} title={label} aria-label={label} {...rest}>
      <Icon name={icon} size={16} />
    </button>
  )
}

/* --------------------------------- inputs --------------------------------- */

const IdCtx = createContext<string | undefined>(undefined)
let autoId = 0

export function Field({ label, hint, children, wide }: { label: string; hint?: string; children: ReactNode; wide?: boolean }) {
  const id = useId()
  return (
    <label className={`field ${wide ? 'wide' : ''}`} htmlFor={id}>
      <span className="field-label">{label}</span>
      <IdCtx.Provider value={id}>{children}</IdCtx.Provider>
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  )
}

export function TextInput({ className = '', ...rest }: React.InputHTMLAttributes<HTMLInputElement>) {
  const id = useContext(IdCtx) ?? `in-${autoId++}`
  return <input id={id} className={`input ${className}`} {...rest} />
}

export function TextArea({ className = '', ...rest }: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const id = useContext(IdCtx) ?? `ta-${autoId++}`
  return <textarea id={id} className={`input area ${className}`} {...rest} />
}

export function Select({ className = '', children, ...rest }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  const id = useContext(IdCtx) ?? `se-${autoId++}`
  return <select id={id} className={`input ${className}`} {...rest}>{children}</select>
}

export function Toggle({ checked, onChange, label, hint, disabled }: { checked: boolean; onChange: (v: boolean) => void; label: string; hint?: string; disabled?: boolean }) {
  return (
    <label className={`toggle ${disabled ? 'disabled' : ''}`}>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={label}
        className={`switch ${checked ? 'on' : ''}`}
        disabled={disabled}
        onClick={() => onChange(!checked)}
      >
        <span />
      </button>
      <span className="toggle-text">
        <span>{label}</span>
        {hint && <small>{hint}</small>}
      </span>
    </label>
  )
}

/* ---------------------------------- misc ---------------------------------- */

export function Card({ children, className = '', as: Tag = 'section' }: { children: ReactNode; className?: string; as?: 'section' | 'div' | 'article' }) {
  return <Tag className={`card ${className}`}>{children}</Tag>
}

export function Pill({ children, tone = 'neutral', dot }: { children: ReactNode; tone?: string; dot?: boolean }) {
  return <span className={`pill ${tone}`}>{dot && <i className="pdot" />}{children}</span>
}

export function Stars({ n, onChange, size = 15 }: { n: number; onChange?: (v: number) => void; size?: number }) {
  return (
    <span className={`stars ${onChange ? 'clickable' : ''}`}>
      {[1, 2, 3, 4, 5].map(v => (
        <button
          key={v}
          type="button"
          className={v <= n ? 'lit' : ''}
          onClick={onChange ? () => onChange(v) : undefined}
          disabled={!onChange}
          aria-label={`${v} star`}
        >
          <Icon name="star" size={size} />
        </button>
      ))}
    </span>
  )
}

export function EmptyState({ icon, title, body, action }: { icon: string; title: string; body?: string; action?: ReactNode }) {
  return (
    <div className="empty-state">
      <span className="empty-icon"><Icon name={icon} size={26} /></span>
      <h3>{title}</h3>
      {body && <p>{body}</p>}
      {action}
    </div>
  )
}

/* ---------------------------------- modal --------------------------------- */

export function Modal({ open, title, subtitle, onClose, children, footer, wide }: {
  open: boolean
  title: string
  subtitle?: string
  onClose: () => void
  children: ReactNode
  footer?: ReactNode
  wide?: boolean
}) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', onKey)
    const first = ref.current?.querySelector<HTMLElement>('input, textarea, select, button')
    first?.focus()
    return () => document.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open) return null
  return (
    <div className="overlay" onMouseDown={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className={`modal ${wide ? 'wide' : ''}`} role="dialog" aria-modal="true" aria-label={title} ref={ref}>
        <header className="modal-head">
          <div>
            <h2>{title}</h2>
            {subtitle && <p>{subtitle}</p>}
          </div>
          <IconButton icon="x" label="Close" onClick={onClose} />
        </header>
        <div className="modal-body">{children}</div>
        {footer && <footer className="modal-foot">{footer}</footer>}
      </div>
    </div>
  )
}

export function ConfirmDialog({ open, title, body, confirmLabel = 'Delete', onConfirm, onClose }: {
  open: boolean
  title: string
  body: string
  confirmLabel?: string
  onConfirm: () => void
  onClose: () => void
}) {
  return (
    <Modal
      open={open}
      title={title}
      onClose={onClose}
      footer={<>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="danger" onClick={() => { onConfirm(); onClose() }}>{confirmLabel}</Button>
      </>}
    >
      <p className="confirm-body">{body}</p>
    </Modal>
  )
}

/* ---------------------------------- toast --------------------------------- */

interface Toast { id: number; text: string; tone: 'info' | 'success' | 'warn' | 'error' }
const ToastCtx = createContext<(text: string, tone?: Toast['tone']) => void>(() => {})
export const useToast = () => useContext(ToastCtx)

export function ToastHost({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([])
  const seq = useRef(0)

  const push = useCallback((text: string, tone: Toast['tone'] = 'info') => {
    const id = ++seq.current
    setItems(list => [...list.slice(-3), { id, text, tone }])
    setTimeout(() => setItems(list => list.filter(t => t.id !== id)), 4200)
  }, [])

  const value = useMemo(() => push, [push])

  return (
    <ToastCtx.Provider value={value}>
      {children}
      <div className="toasts">
        {items.map(t => (
          <div key={t.id} className={`toast ${t.tone}`}>
            <Icon name={t.tone === 'error' || t.tone === 'warn' ? 'flask' : 'check'} size={15} />
            <span>{t.text}</span>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}

/* ------------------------------- page header ------------------------------ */

export function PageHeader({ eyebrow, title, subtitle, actions }: { eyebrow?: string; title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <header className="page-head">
      <div>
        {eyebrow && <span className="eyebrow">{eyebrow}</span>}
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  )
}
