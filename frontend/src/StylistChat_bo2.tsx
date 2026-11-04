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
function FormattedMessage({ text }: { text: string }) {
  const lines = text.split('\n')

  return (
    <div style={{ display: 'grid', gap: '6px' }}>
      {lines.map((line, idx) => {
        const trimmed = line.trim()
        if (!trimmed) return <div key={idx} style={{ height: '4px' }} />

        // Heading ##
        if (trimmed.startsWith('## ')) {
          return (
            <h4
              key={idx}
              style={{
                margin: '6px 0 2px',
                fontSize: '0.88rem',
                color: 'var(--burgundy)',
                fontWeight: 600,
              }}
            >
              {renderInlineBold(trimmed.replace('## ', ''))}
            </h4>
          )
        }

        // Bullet point
        if (trimmed.startsWith('- ') || trimmed.startsWith('* ')) {
          return (
            <div
              key={idx}
              style={{
                display: 'flex',
                gap: '6px',
                paddingLeft: '4px',
                fontSize: '0.82rem',
              }}
            >
              <span style={{ color: 'var(--rose)' }}>•</span>
              <span>{renderInlineBold(trimmed.slice(2))}</span>
            </div>
          )
        }

        // Numbered list item
        if (/^\d+\.\s/.test(trimmed)) {
          const match = trimmed.match(/^(\d+\.)\s*(.*)/)
          return (
            <div
              key={idx}
              style={{
                display: 'flex',
                gap: '6px',
                paddingLeft: '4px',
                fontSize: '0.82rem',
              }}
            >
              <strong style={{ color: 'var(--burgundy)' }}>{match ? match[1] : ''}</strong>
              <span>{renderInlineBold(match ? match[2] : trimmed)}</span>
            </div>
          )
        }

        // Regular paragraph
        return (
          <p key={idx} style={{ margin: 0, fontSize: '0.82rem', lineHeight: 1.5 }}>
            {renderInlineBold(trimmed)}
          </p>
        )
      })}
    </div>
  )
}

/**
 * Render **bold** markdown tags cleanly.
 */
function renderInlineBold(content: string) {
  const parts = content.split(/(\*\*.*?\*\*)/g)
  return parts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return (
        <strong key={i} style={{ color: 'var(--burgundy)' }}>
          {part.slice(2, -2)}
        </strong>
      )
    }
    return part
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
          <MessageCircle size={22} />
          <div>
            <h3>Your personal stylist</h3>
            <p>
              AI-powered fashion assistant
              {sessionId && (
                <span
                  style={{
                    marginLeft: '8px',
                    fontSize: '0.65rem',
                    background: 'var(--blush)',
                    color: 'var(--burgundy)',
                    padding: '2px 6px',
                    borderRadius: '4px',
                  }}
                  title={`Active session ID: ${sessionId}`}
                >
                  Active Session
                </span>
              )}
            </p>
          </div>
        </div>

        {/* New Session Button */}
        {sessionId && (
          <button
            type="button"
            className="icon-button"
            onClick={onNewSession}
            title="Start a new chat session"
            aria-label="Start new session"
          >
            <RotateCcw size={16} />
          </button>
        )}
      </div>

      {/* Messages Scroll View */}
      <div className="messages" style={{ flex: 1, overflowY: 'auto' }}>
        {messages.map((m) => (
          <div
            key={m.id}
            className={`message ${m.from}`}
            style={{
              borderColor: m.isError ? 'var(--rose)' : undefined,
              background: m.isError ? '#fff2f2' : undefined,
            }}
          >
            {m.from === 'user' ? (
              m.text
            ) : (
              <div>
                <FormattedMessage text={m.text} />
                {m.tools_called && m.tools_called.length > 0 && (
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '4px',
                      marginTop: '8px',
                      fontSize: '0.65rem',
                      color: 'var(--taupe)',
                      borderTop: '1px solid rgba(0,0,0,0.06)',
                      paddingTop: '4px',
                    }}
                  >
                    <Sparkles size={11} color="var(--rose)" />
                    <span>Updated recommendations based on your preferences</span>
                  </div>
                )}
              </div>
            )}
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

      {/* Quick Suggestions */}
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

      {/* Chat Input */}
      <form className="chat-input" onSubmit={handleSubmit}>
        <input
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
          placeholder="Ask your stylist (e.g. 'Show me a work look without heels')"
          aria-label="Message your stylist"
          disabled={loading}
        />
        <button
          type="submit"
          className="icon-button"
          disabled={loading || !inputText.trim()}
          title="Send message"
          aria-label="Send message"
        >
          <Send size={16} />
        </button>
      </form>
    </aside>
  )
}
