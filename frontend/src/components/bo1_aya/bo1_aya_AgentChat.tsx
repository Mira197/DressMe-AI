import { useEffect, useRef, useState, type ComponentType } from "react"
import { Send, Sparkles, X } from "lucide-react"
import {
  bo1AyaCanApprove,
  bo1AyaWardrobeApi,
} from "../../services/bo1_aya_wardrobeApi"
import type {
  BO1AyaConfirmation,
  BO1AyaGarment,
  BO1AyaGallerySelection,
} from "../../types/bo1_aya_types"
import type { BO1AyaButtonProps } from "./bo1_aya_WardrobeCard"
import BO1AyaMarkdownView from "./bo1_aya_MarkdownView"
import { customerText } from "../../services/bo1_aya_englishCopy"
import type {BO1AyaChatWardrobePage} from "../../types/bo1_aya_types"
import BO1AyaChatWardrobePageView from "./bo1_aya_ChatWardrobePage"
import "./bo1_aya_AgentChat.css"
import type { BO1AyaPassportAyaTarget } from "./bo1_aya_passportAyaContextPolicy"
import {
  bo1AyaChatPlaceholder,
  bo1AyaTargetIndicatorText,
  bo1AyaTargetResponseIsCurrent,
} from "./bo1_aya_passportAyaContextPolicy"

type Message = { from: "user" | "agent"; text: string; page?: BO1AyaChatWardrobePage | null }
const sessionKey = "bo1_aya_api_session_id"
const messagesKey = "bo1_aya_api_chat_messages"
const pendingKey = "bo1_aya_api_pending_confirmation"

function sessionId(): string {
  const saved = localStorage.getItem(sessionKey)
  if (saved && /^[0-9a-f-]{36}$/i.test(saved)) return saved
  const next = crypto.randomUUID()
  localStorage.setItem(sessionKey, next)
  return next
}

function cachedMessages(): Message[] {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(messagesKey) || "[]")
    return Array.isArray(value)
      ? value.filter((entry): entry is Message =>
          Boolean(
            entry &&
              typeof entry === "object" &&
              (entry.from === "user" || entry.from === "agent") &&
              typeof entry.text === "string",
          ),
        )
      : []
  } catch {
    return []
  }
}

type Props = {
  initialPrompt: string
  onWardrobeChanged: () => Promise<void>
  onGalleryRequestStart: (sessionId: string, requestId: string) => void
  onGallerySelection: (
    selection: BO1AyaGallerySelection | null,
    sessionId: string,
    requestId: string,
  ) => void
  Button: ComponentType<BO1AyaButtonProps>
  /** Optional passport context target for the current session. */
  ayaTarget?: BO1AyaPassportAyaTarget | null
  /** Called when the user explicitly removes the garment context. */
  onClearTarget?: () => void
}

export default function BO1AyaAgentChat({
  initialPrompt,
  onWardrobeChanged,
  onGalleryRequestStart,
  onGallerySelection,
  Button,
  ayaTarget,
  onClearTarget,
}: Props) {

  const [session] = useState(sessionId)
  const [messages, setMessages] = useState<Message[]>(cachedMessages)
  const [text, setText] = useState("")
  const [pending, setPending] = useState<BO1AyaConfirmation | null>(null)
  const [pendingGarment, setPendingGarment] = useState<BO1AyaGarment | null>(
    null,
  )
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const mounted = useRef(false)
  const activeRequest = useRef<string | null>(null)
  const currentTarget = useRef({ id: ayaTarget?.garmentId ?? null, revision: 0 })
  if (currentTarget.current.id !== (ayaTarget?.garmentId ?? null)) {
    currentTarget.current = { id: ayaTarget?.garmentId ?? null, revision: currentTarget.current.revision + 1 }
  }

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      if (activeRequest.current)
        onGallerySelection(null, session, activeRequest.current)
      activeRequest.current = null
    }
  }, [onGallerySelection, session])

  useEffect(() => {
    if (initialPrompt) setText(initialPrompt)
  }, [initialPrompt])
  useEffect(() => {
    localStorage.setItem(messagesKey, JSON.stringify(messages.slice(-100)))
  }, [messages])
  useEffect(() => {
    const id = localStorage.getItem(pendingKey)
    if (!id) return
    void bo1AyaWardrobeApi
      .confirmation(id, session)
      .then((record) => {
        if (record.status === "pending" || record.status === "expired")
          setPending(record)
        else localStorage.removeItem(pendingKey)
      })
      .catch(() => localStorage.removeItem(pendingKey))
  }, [session])

  useEffect(() => {
    if (!pending?.garment_id) {
      setPendingGarment(null)
      return
    }
    let active = true
    bo1AyaWardrobeApi
      .getGarment(pending.garment_id)
      .then((item) => {
        if (active) setPendingGarment(item)
      })
      .catch(() => {
        if (active) setPendingGarment(null)
      })
    return () => {
      active = false
    }
  }, [pending?.garment_id])

  async function send(pageRequest?: {page:BO1AyaChatWardrobePage;offset:number}) {
    const message = pageRequest ? `Show wardrobe items starting at item ${pageRequest.offset+1}.` : text.trim()
    if (!message || busy || pending) return
    const requestId = crypto.randomUUID()
    const sentTarget = { ...currentTarget.current }
    const targetIsCurrent = () => bo1AyaTargetResponseIsCurrent(
      sentTarget.id, currentTarget.current.id, sentTarget.revision, currentTarget.current.revision,
    )
    activeRequest.current = requestId
    onGalleryRequestStart(session, requestId)
    setBusy(true)
    setError(null)
    setText("")
    setMessages((old) => [...old, { from: "user", text: message }])
    let responseReceived = false
    try {
      // Forward the passport target hint if one is set.
      // The server re-validates ownership on every turn — this is a hint only.
      const response = await bo1AyaWardrobeApi.chat(
        session,
        message,
        sentTarget.id,
        pageRequest ? {offset:pageRequest.offset,limit:pageRequest.page.limit,...pageRequest.page.filters} : undefined,
      )
      if (
        !mounted.current ||
        activeRequest.current !== requestId ||
        localStorage.getItem(sessionKey) !== session
      )
        return
      responseReceived = true
      onGallerySelection(targetIsCurrent() ? response.gallery_selection ?? null : null, session, requestId)
      setMessages((old) => [...old, { from: "agent", text: targetIsCurrent()
        ? response.message
        : `Reply to your previous question (your selection has changed):

${response.message}`, page: targetIsCurrent() ? response.wardrobe_page : null }])
      if (
        response.status === "awaiting_confirmation" &&
        response.confirmation
      ) {
        const id = response.confirmation.confirmation_id
        const verified = await bo1AyaWardrobeApi.confirmation(id, session)
        if (
          !mounted.current ||
          activeRequest.current !== requestId ||
          localStorage.getItem(sessionKey) !== session
        )
          return
        const target = response.confirmation_required?.target_garment_ids[0]
        if (
          !target ||
          (!bo1AyaCanApprove(verified, target) &&
            !(verified.status === "expired" && verified.garment_id === target))
        ) {
          setError(
            "This confirmation is not active for the selected item and conversation.",
          )
        } else {
          setPending(verified)
          localStorage.setItem(pendingKey, id)
        }
      } else if (!targetIsCurrent())
        setError("Your selection changed while Aya was replying. Ask about your current item.")
      else if (response.status === "failed")
        setError(customerText(response.message, "Aya could not finish your request. Please try again."))
      await onWardrobeChanged()
    } catch (failure) {
      if (!responseReceived) onGallerySelection(null, session, requestId)
      if (mounted.current && activeRequest.current === requestId)
        setError(
          failure instanceof Error
            ? failure.message
            : "Aya is temporarily unavailable",
        )
    } finally {
      if (mounted.current && activeRequest.current === requestId) {
        activeRequest.current = null
        setBusy(false)
      }
    }
  }

  async function decide(decision: "approve" | "reject" | "cancel") {
    if (!pending || busy) return
    setBusy(true)
    setError(null)
    try {
      const current = await bo1AyaWardrobeApi.confirmation(
        pending.confirmation_id,
        session,
      )
      if (
        !bo1AyaCanApprove(current, pending.garment_id) &&
        !(
          decision === "cancel" &&
          current.status === "expired" &&
          current.garment_id === pending.garment_id
        )
      )
        throw new Error("This confirmation is no longer active.")
      const outcome = await bo1AyaWardrobeApi.decide(
        pending.confirmation_id,
        session,
        decision,
      )
      setMessages((old) => [
        ...old,
        { from: "agent", text: customerText(outcome.message, "Your decision was received. Check your wardrobe for the latest status.") },
      ])
      setPending(null)
      localStorage.removeItem(pendingKey)
      await onWardrobeChanged()
    } catch (failure) {
      setError(
        failure instanceof Error ? failure.message : "Unable to save your decision",
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="chat">
      <div className="chat-title">
        <Sparkles />
        <div>
          <h3>Aya</h3>
          <p>Your wardrobe. Your style. Let's talk.</p>
        </div>
      </div>
      <div className="messages" aria-live="polite">
        {messages.map((message, index) => (
          <div
            key={`${index}-${message.from}`}
            className={`message ${
              message.from === "user" ? "user" : "stylist"
            }`}
          >
            <strong style={{ display: "block", marginBottom: "4px" }}>
              {message.from === "user" ? "You" : "Aya"}
            </strong>
            <BO1AyaMarkdownView content={message.from === "user" ? message.text : customerText(message.text, "Aya could not display this reply. Please try again. Check your wardrobe and any pending confirmation for the latest status.")} />
            {message.from === "agent" && message.page && <BO1AyaChatWardrobePageView page={message.page} busy={busy || Boolean(pending)} onPage={(page,offset)=>void send({page,offset})} />}
          </div>
        ))}
      </div>
      {pending && (
        <div className="panel" role="alert">
          <strong>
            {pending.status === "expired"
              ? "Confirmation expired"
              : "Please confirm your decision"}
          </strong>
          <p>
            Item:{" "}
            <strong>
              {pendingGarment
                ? [
                    pendingGarment.metadata.color,
                    pendingGarment.metadata.category,
                    pendingGarment.metadata.style
                      ? `· style ${pendingGarment.metadata.style}`
                      : null,
                    pendingGarment.metadata.season
                      ? `· season ${pendingGarment.metadata.season}`
                      : null,
                  ]
                    .filter(Boolean)
                    .join(" ")
                : "Selected item"}
            </strong>
          </p>
          <p>Expires: {new Date(pending.expires_at).toLocaleString()}</p>
          <p>A chat reply does not approve this action. Use the confirmation buttons below.</p>
          {pending.status === "pending" &&
            new Date(pending.expires_at).getTime() > Date.now() && (
              <div className="modal-actions">
                <Button disabled={busy} onClick={() => void decide("approve")}>
                  Confirm Removal
                </Button>
                <Button
                  disabled={busy}
                  variant="outline"
                  onClick={() => void decide("reject")}
                >
                  Keep This Item
                </Button>
              </div>
            )}
          <Button
            disabled={busy}
            variant="ghost"
            onClick={() => void decide("cancel")}
          >
            {pending.status === "expired"
              ? "Close Expired Request"
              : "Cancel"}
          </Button>
        </div>
      )}
      {error && <p role="alert">{customerText(error)}</p>}
      {busy && <p role="status">Aya is replying…</p>}
      <div className="chat-input">
        {ayaTarget && !pending && (
          <div
            className="chat-target-indicator"
            role="status"
            aria-live="polite"
          >
            <span>{bo1AyaTargetIndicatorText(ayaTarget)}</span>
            {onClearTarget && (
              <button
                type="button"
                aria-label="Remove item context"
                onClick={onClearTarget}
              >
                <X aria-hidden="true" />
              </button>
            )}
          </div>
        )}
        <input
          aria-label="Message Aya"
          value={text}
          disabled={busy || Boolean(pending)}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") void send()
          }}
          placeholder={bo1AyaChatPlaceholder(Boolean(pending), ayaTarget ?? null)}
        />
        <Button
          disabled={busy || Boolean(pending) || !text.trim()}
          onClick={() => void send()}
        >
          <Send /> Send
        </Button>
      </div>
    </div>
  )
}
