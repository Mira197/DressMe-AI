import { useEffect, useRef, type ReactNode } from "react"
import { MessageCircle, X } from "lucide-react"
import { bo1AyaAssistantVisible } from "./bo1_aya_wardrobeUXPolicy"
export default function BO1AyaFloatingAssistant({ open, obstructed, onToggle, children }: { open: boolean; obstructed: boolean; onToggle: () => void; children: ReactNode }) {
  const visible = bo1AyaAssistantVisible(open, obstructed)
  const panel = useRef<HTMLElement>(null), launcher = useRef<HTMLButtonElement>(null)
  const toggle = useRef(onToggle); toggle.current = onToggle
  useEffect(() => {
    if (!visible) return
    panel.current?.querySelector<HTMLElement>("button")?.focus()
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.stopPropagation(); toggle.current(); launcher.current?.focus() }
    }
    panel.current?.addEventListener("keydown", key)
    return () => panel.current?.removeEventListener("keydown", key)
  }, [visible])
  return <div className="bo1-ux-assistant" hidden={obstructed}>
    <section ref={panel} className="bo1-ux-assistant-panel" role="dialog" aria-modal="false" aria-label="Conversation with Aya" hidden={!visible}>
      <header><span>Your personal style assistant</span><button type="button" aria-label="Minimize Aya" onClick={() => { onToggle(); launcher.current?.focus() }}><X /></button></header>
      {children}
    </section>
    <button ref={launcher} type="button" className="bo1-ux-assistant-launcher" aria-expanded={visible} aria-label={visible ? "Minimize personal stylist chat" : "Ask my stylist"} onClick={onToggle}><MessageCircle aria-hidden="true" />{visible ? "Minimize" : "Ask My Stylist ✨"}</button>
  </div>
}
