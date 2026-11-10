import { useEffect, type ReactNode } from "react"
import { X } from "lucide-react"

export function Button({ children, onClick, variant = "primary", className = "", type = "button", disabled = false }: {
  children: ReactNode; onClick?: () => void; variant?: "primary" | "soft" | "outline" | "ghost"; className?: string; type?: "button" | "submit"; disabled?: boolean
}) {
  return <button type={type} disabled={disabled} onClick={onClick} className={`btn btn-${variant} ${className}`}>{children}</button>
}

export function IconButton({ label, children, onClick, active = false }: { label: string; children: ReactNode; onClick?: () => void; active?: boolean }) {
  return <button type="button" aria-label={label} title={label} onClick={onClick} className={`icon-button ${active ? "active" : ""}`}>{children}</button>
}

export function Modal({ title, children, onClose, wide = false, className = "" }: { title: string; children: ReactNode; onClose: () => void; wide?: boolean; className?: string }) {
  useEffect(() => {
    const close = (event: KeyboardEvent) => event.key === "Escape" && onClose()
    window.addEventListener("keydown", close)
    return () => window.removeEventListener("keydown", close)
  }, [onClose])
  return <div className="modal-backdrop" role="presentation" onMouseDown={onClose}>
    <section className={`modal ${wide ? "modal-wide" : ""} ${className}`} role="dialog" aria-modal="true" aria-label={title} onMouseDown={(e) => e.stopPropagation()}>
      <div className="modal-head"><div><span className="eyebrow">DressMe</span><h2>{title}</h2></div><IconButton label="Close dialog" onClick={onClose}><X /></IconButton></div>
      {children}
    </section>
  </div>
}

export function PageTitle({ eyebrow, title, subtitle, action }: { eyebrow?: string; title: string; subtitle?: string; action?: ReactNode }) {
  return <header className="page-title"><div>{eyebrow && <span className="eyebrow">{eyebrow}</span>}<h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>{action}</header>
}
