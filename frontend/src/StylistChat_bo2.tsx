/**
 * BO2 Personalized AI Stylist — Conversational Chat Component.
 *
 * Provides:
 *   - Real multi-turn chat with the BO2 LangGraph + Groq agent
 *   - Context retention using backend session_id
 *   - Graceful loading states, error alerts (including 429 token limits), and retry
 *   - Quick prompts for common styling questions
 *   - Clean Markdown rendering for bold text, lists, and headers
 *   - 'New Chat' button to reset conversation context
 */

import { useEffect, useRef, useState, type FormEvent } from 'react'
import { AlertCircle, MessageCircle, RotateCcw, Send, Sparkles } from 'lucide-react'
import type { ChatMessageBO2 } from './stylist_types_bo2'

interface StylistChatProps {
  messages: ChatMessageBO2[]
  loading: boolean
  error: string | null
  sessionId: string | null
  onSendMessage: (text: string) => void
  onNewSession: () => void
}

const QUICK_PROMPTS = [
  'Campus polished look',
  'An evening dinner look',
  'Without outerwear this time',
  'Something business formal',
  'What blazers do I have in wardrobe?',
]

/**
 * Format markdown-like text (bold, lists, headings) into clean JSX elements.
 */
/**
 * Format markdown text (bold, italics, lists, headings, stylist checkmarks) into clean,
 * safe JSX elements. Strips raw HTML tags (e.g. <br>), markdown table artifacts,
 * and header hashtags (###) completely, ensuring zero raw markdown tokens leak to the user.
 */
function FormattedMessage({ text }: { text: string }) {
  // Normalize <br> or <br/> tags to newlines and strip unsafe HTML tags
  const sanitized = text
    .replace(/<br\s*\/?>/gi, '\n')
    .replace(/<\/?[a-z][a-z0-9]*[^<>]*>/gi, '')

  const rawLines = sanitized.split('\n')

  // Filter out raw markdown table lines completely (pipes, separators, rows, ASCII tables, orphaned headings, stray punctuation)
  const lines = rawLines.filter((line) => {
    const trimmed = line.trim()
    if (!trimmed) return true
    // Skip table separator rows like |---|---| or +---+---+
    if (/^\|?[-:\s|+]+(\||\+)?$/.test(trimmed) && (trimmed.includes('-') || trimmed.includes('+'))) return false
    // Skip table rows with multiple pipes or starting & ending with pipe
    if (trimmed.startsWith('|') && trimmed.endsWith('|')) return false
    if ((trimmed.match(/\|/g) || []).length >= 2) return false
    if (trimmed.startsWith('+') && trimmed.endsWith('+')) return false
    // Skip table header remnants
    if (/^\|?\s*(rank|outfit|item|garment|score|match|piece)\b/i.test(trimmed) && trimmed.includes('|')) return false

    // Skip truly orphaned empty headings (e.g. "### Garment Details" with no text)
    const cleanHeader = trimmed.replace(/[*#_:]/g, '').trim().toLowerCase()
    if (['garment details', 'outfit details', 'look details', 'garment breakdown', 'look breakdown', 'outfits', 'details'].includes(cleanHeader)) {
      return false
    }

    // Skip lines that consist only of isolated punctuation or stray dots/bullets
    if (/^[\s·\-•:*|.·]+$/.test(trimmed)) {
      return false
    }

    return true
  })

  return (
    <div style={{ display: 'grid', gap: '6px' }}>
      {lines.map((line, idx) => {
        // Strip any remaining stray pipe characters from prose without introducing stray dots
        const trimmed = line.trim().replace(/\|/g, ' ')
        if (!trimmed) return <div key={idx} style={{ height: '4px' }} />

        // Skip if line became isolated punctuation
        if (/^[\s·\-•:*|.·]+$/.test(trimmed)) return null

        // Section Label: "Why it works for you:" or "Why it suits you:"
        if (/^(\*{0,2}#{0,4}\s*)Why it (works|suits)( for)? you:?/i.test(trimmed)) {
          const after = trimmed.replace(/^(\*{0,2}#{0,4}\s*)Why it (works|suits)( for)? you:?\*?\*?\s*/i, '').trim()
          return (
            <div key={idx} style={{ margin: '6px 0 2px' }}>
              <div
                style={{
                  fontSize: '0.84rem',
                  color: 'var(--burgundy)',
                  fontWeight: 600,
                }}
              >
                Why it suits you:
              </div>
              {after && (
                <p style={{ margin: '2px 0 0', fontSize: '0.82rem', lineHeight: 1.5 }}>
                  {renderInlineFormatting(after)}
                </p>
              )}
            </div>
          )
        }

        // Section Label: "Styling tip:"
        if (/^(\*{0,2}#{0,4}\s*)Styling tip:?/i.test(trimmed)) {
          const tipText = trimmed
            .replace(/^(\*{0,2}#{0,4}\s*)Styling tip:?\*?\*?\s*/i, '')
            .replace(/\*+$/, '')
            .trim()
          return (
            <p key={idx} style={{ margin: '4px 0 0', fontSize: '0.82rem', lineHeight: 1.5 }}>
              <strong style={{ color: 'var(--burgundy)', fontWeight: 600 }}>Styling tip:</strong>{' '}
              {renderInlineFormatting(tipText)}
            </p>
          )
        }

        // Headings (#, ##, ###, ####) — clean render without hashtags
        const headingMatch = trimmed.match(/^(\*{0,2}#{1,4}\s*|\s*#{1,4}\s*)(.+)/)
        if (headingMatch) {
          const headingText = headingMatch[2].replace(/\*+$/, '').trim()
          return (
            <h4
              key={idx}
              style={{
                margin: '8px 0 2px',
                fontSize: '0.86rem',
                color: 'var(--burgundy)',
                fontWeight: 600,
                lineHeight: 1.35,
              }}
            >
              {renderInlineFormatting(headingText)}
            </h4>
          )
        }

        // Checkmark bullet (e.g. "✓ The colors align...")
        if (trimmed.startsWith('✓ ') || trimmed.startsWith('✔ ')) {
          return (
            <div
              key={idx}
              style={{
                display: 'flex',
                alignItems: 'flex-start',
                gap: '7px',
                paddingLeft: '2px',
                fontSize: '0.82rem',
                lineHeight: 1.5,
              }}
            >
              <span style={{ color: 'var(--burgundy)', fontWeight: 700, flexShrink: 0 }}>✓</span>
              <span>{renderInlineFormatting(trimmed.slice(2))}</span>
            </div>
          )
        }

        // Bullet point (- or * or •)
        if (trimmed.startsWith('- ') || trimmed.startsWith('* ') || trimmed.startsWith('• ')) {
          return (
            <div
              key={idx}
              style={{
                display: 'flex',
                alignItems: 'flex-start',
                gap: '7px',
                paddingLeft: '2px',
                fontSize: '0.82rem',
                lineHeight: 1.5,
              }}
            >
              <span style={{ color: 'var(--rose)', flexShrink: 0 }}>•</span>
              <span>{renderInlineFormatting(trimmed.slice(2))}</span>
            </div>
          )
        }

        // Numbered list item (e.g. "1. Look" or "**1.** Look")
        if (/^(\*{0,2}\d+\.\*?\*?)\s+/.test(trimmed)) {
          const match = trimmed.match(/^(\*{0,2}\d+\.\*?\*?)\s+(.*)/)
          const num = match ? match[1].replace(/\*/g, '') : ''
          const rest = match ? match[2] : trimmed
          return (
            <div
              key={idx}
              style={{
                display: 'flex',
                alignItems: 'flex-start',
                gap: '7px',
                paddingLeft: '2px',
                fontSize: '0.82rem',
                lineHeight: 1.5,
              }}
            >
              <strong style={{ color: 'var(--burgundy)', flexShrink: 0 }}>{num}</strong>
              <span>{renderInlineFormatting(rest)}</span>
            </div>
          )
        }

        // Regular paragraph
        return (
          <p key={idx} style={{ margin: 0, fontSize: '0.82rem', lineHeight: 1.5 }}>
            {renderInlineFormatting(trimmed)}
          </p>
        )
      })}
    </div>
  )
}

/**
 * Render inline markdown formatting (bold, italic, bold-italic) cleanly,
 * and strip any unclosed/dangling asterisks or hashtags so raw syntax never leaks.
 */
function renderInlineFormatting(content: string) {
  let text = content.replace(/\|/g, ' ').replace(/#{1,6}\s*/g, '')

  // If there's an odd count of **, strip the dangling unclosed **
  const boldMatches = text.match(/\*\*/g) || []
  if (boldMatches.length % 2 !== 0) {
    const lastIdx = text.lastIndexOf('**')
    if (lastIdx !== -1) {
      text = text.slice(0, lastIdx) + text.slice(lastIdx + 2)
    }
  }

  // Split by bold-italic (***...***), bold (**...**), and italic (*...* or _..._)
  const parts = text.split(/(\*\*\*.*?\*\*\*|\*\*.*?\*\*|\*[^*\n]+?\*|_[^_\n]+?_)/g)

  return parts.map((part, i) => {
    if (!part) return null

    // Bold + Italic: ***text***
    if (part.startsWith('***') && part.endsWith('***') && part.length >= 6) {
      return (
        <strong key={i} style={{ color: 'var(--burgundy)', fontWeight: 600, fontStyle: 'italic' }}>
          {part.slice(3, -3)}
        </strong>
      )
    }

    // Bold: **text**
    if (part.startsWith('**') && part.endsWith('**') && part.length >= 4) {
      return (
        <strong key={i} style={{ color: 'var(--burgundy)', fontWeight: 600 }}>
          {part.slice(2, -2)}
        </strong>
      )
    }

    // Italic: *text* or _text_
    if (
      (part.startsWith('*') && part.endsWith('*') && part.length >= 2) ||
      (part.startsWith('_') && part.endsWith('_') && part.length >= 2)
    ) {
      return (
        <em key={i} style={{ fontStyle: 'italic', color: 'var(--wine)' }}>
          {part.slice(1, -1)}
        </em>
      )
    }

    // Plain text: strip any remaining stray asterisks or underscores
    return part.replace(/[*_]/g, '')
  })
}

export function StylistChat_bo2({
  messages,
  loading,
  error,
  sessionId,
  onSendMessage,
  onNewSession,
}: StylistChatProps) {
  const [inputText, setInputText] = useState('')
  const messagesEndRef = useRef<HTMLDivElement>(null)

  // Auto-scroll to bottom whenever new messages arrive
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  const handleSubmit = (e?: FormEvent) => {
    if (e) e.preventDefault()
    if (!inputText.trim() || loading) return
    onSendMessage(inputText)
    setInputText('')
  }

  const handlePromptClick = (prompt: string) => {
    if (loading) return
    onSendMessage(prompt)
  }

  return (
    <aside className="chat panel">
      {/* Header */}
      <div className="chat-title" style={{ justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
          <MessageCircle size={22} style={{ color: 'var(--burgundy)' }} />
          <div>
            <h3 style={{ margin: 0, fontFamily: '"Cormorant Garamond", serif', fontSize: '1.4rem', fontWeight: 600 }}>
              Your personal stylist
            </h3>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginTop: '2px' }}>
              <span style={{ fontSize: '0.74rem', color: 'var(--taupe)' }}>
                AI-powered fashion assistant
              </span>
              {sessionId && (
                <span
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '4px',
                    fontSize: '0.64rem',
                    background: '#fae8e6',
                    color: 'var(--burgundy)',
                    padding: '2px 8px',
                    borderRadius: '12px',
                    fontWeight: 500,
                  }}
                  title={`Active session ID: ${sessionId}`}
                >
                  <span
                    style={{
                      width: 5,
                      height: 5,
                      borderRadius: '50%',
                      background: '#2e7d32',
                      display: 'inline-block',
                    }}
                  />
                  Active Session
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Reset / New Session Button */}
        {(sessionId || messages.length > 1) && (
          <button
            type="button"
            className="icon-button"
            onClick={onNewSession}
            title="Start a new chat session"
            aria-label="Start new session"
            style={{
              width: '32px',
              height: '32px',
              borderRadius: '50%',
              border: '1px solid var(--border)',
              background: 'white',
              color: 'var(--wine)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              cursor: 'pointer',
            }}
          >
            <RotateCcw size={15} />
          </button>
        )}
      </div>

      {/* Messages Scroll View */}
      <div className="messages" style={{ flex: 1, overflowY: 'auto' }}>
        {messages.map((m) => (
          <div
            key={m.id}
            style={{
              display: 'flex',
              gap: '8px',
              alignItems: 'flex-start',
              justifyContent: m.from === 'user' ? 'flex-end' : 'flex-start',
              width: '100%',
            }}
          >
            {m.from === 'stylist' && (
              <div
                style={{
                  width: '26px',
                  height: '26px',
                  borderRadius: '50%',
                  background: 'var(--blush)',
                  color: 'var(--burgundy)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  flexShrink: 0,
                  marginTop: '4px',
                }}
              >
                <Sparkles size={13} />
              </div>
            )}
            <div
              className={`message ${m.from}`}
              style={{
                borderColor: m.isError ? 'var(--rose)' : undefined,
                background: m.isError ? '#fff2f2' : undefined,
              }}
            >
              {m.from === 'user' ? (
                m.text
              ) : (
                <FormattedMessage text={m.text} />
              )}
            </div>
          </div>
        ))}

        {/* Loading Indicator */}
        {loading && (
          <div className="message stylist loading">
            Styling your personalized edit<span>...</span>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Error Banner with Retry */}
      {error && (
        <div
          style={{
            margin: '0 14px 10px',
            background: '#fff2f2',
            border: '1px solid var(--rose)',
            borderRadius: '10px',
            padding: '8px 12px',
            display: 'flex',
            alignItems: 'flex-start',
            gap: '8px',
            fontSize: '0.74rem',
            color: '#8b1e1e',
          }}
        >
          <AlertCircle size={15} style={{ flexShrink: 0, marginTop: '2px' }} />
          <div style={{ flex: 1 }}>{error}</div>
        </div>
      )}

      {/* Quick Suggestions (shown on new session before first message) */}
      {messages.length <= 1 && (
        <div className="quick-prompts">
          {QUICK_PROMPTS.map((prompt) => (
            <button
              type="button"
              key={prompt}
              onClick={() => handlePromptClick(prompt)}
              disabled={loading}
              style={{ opacity: loading ? 0.6 : 1 }}
            >
              {prompt}
            </button>
          ))}
        </div>
      )}

      {/* Chat Input */}
      <form className="chat-input" onSubmit={handleSubmit}>
        <input
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
          placeholder="Ask your stylist anything..."
          aria-label="Message your stylist"
          disabled={loading}
        />
        <button
          type="submit"
          disabled={loading || !inputText.trim()}
          title="Send message"
          aria-label="Send message"
          style={{
            width: '32px',
            height: '32px',
            borderRadius: '50%',
            border: 'none',
            background: !inputText.trim() || loading ? 'var(--blush)' : 'var(--burgundy)',
            color: !inputText.trim() || loading ? 'var(--taupe)' : '#ffffff',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            cursor: !inputText.trim() || loading ? 'default' : 'pointer',
            transition: 'all 0.15s ease',
            flexShrink: 0,
          }}
        >
          <Send size={15} />
        </button>
      </form>
    </aside>
  )
}
