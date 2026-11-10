import { type ReactNode } from "react"
import {
  bo1AyaParseInline,
  bo1AyaParseMarkdownBlocks,
  bo1AyaSplitTableCellLines,
  type InlineToken,
} from "./bo1_aya_markdownParser"

function renderTokens(tokens: InlineToken[], keyPrefix: string): ReactNode {
  return tokens.map((token, index) => {
    const key = `${keyPrefix}-${index}`
    switch (token.type) {
      case "text":
        return <span key={key}>{token.text}</span>
      case "bold":
        return (
          <strong key={key} style={{ fontWeight: 600, color: "var(--wine)" }}>
            {renderTokens(token.children, `${key}-b`)}
          </strong>
        )
      case "italic":
        return (
          <em key={key} style={{ fontStyle: "italic" }}>
            {renderTokens(token.children, `${key}-i`)}
          </em>
        )
      case "bold-italic":
        return (
          <strong key={key} style={{ fontWeight: 600, color: "var(--wine)" }}>
            <em style={{ fontStyle: "italic" }}>
              {renderTokens(token.children, `${key}-bi`)}
            </em>
          </strong>
        )
      case "code":
        return (
          <code
            key={key}
            style={{
              background: "rgba(103, 34, 60, 0.08)",
              padding: "1px 5px",
              borderRadius: "4px",
              fontSize: "0.85em",
              fontFamily: "monospace",
              color: "var(--wine)",
            }}
          >
            {token.text}
          </code>
        )
      case "link":
        if (!token.href) {
          return <span key={key}>{token.text}</span>
        }
        return (
          <a
            key={key}
            href={token.href}
            target="_blank"
            rel="noopener noreferrer"
            style={{
              color: "var(--rose)",
              textDecoration: "underline",
              wordBreak: "break-all",
            }}
          >
            {token.text}
          </a>
        )
    }
  })
}

function renderInlineString(text: string, keyPrefix: string): ReactNode {
  return renderTokens(bo1AyaParseInline(text), keyPrefix)
}

function renderParagraphLines(lines: string[], keyPrefix: string): ReactNode {
  return lines.map((line, index) => (
    <span key={`${keyPrefix}-line-${index}`}>
      {index > 0 && <br />}
      {renderInlineString(line, `${keyPrefix}-line-${index}`)}
    </span>
  ))
}

export default function BO1AyaMarkdownView({ content }: { content: string }) {
  const blocks = bo1AyaParseMarkdownBlocks(content)

  return (
    <div
      className="bo1-chat-markdown"
      style={{
        display: "grid",
        gap: "6px",
        width: "100%",
        wordBreak: "normal",
        overflowWrap: "anywhere",
        minWidth: 0,
      }}
    >
      {blocks.map((block, index) => {
        const blockKey = `block-${index}`
        switch (block.type) {
          case "heading": {
            if (block.level === 1) {
              return (
                <h2
                  key={blockKey}
                  style={{
                    fontSize: "1.15rem",
                    margin: "8px 0 4px",
                    color: "var(--wine)",
                    fontFamily: '"Cormorant Garamond", serif',
                    fontWeight: 600,
                  }}
                >
                  {renderInlineString(block.text, blockKey)}
                </h2>
              )
            }
            if (block.level === 2) {
              return (
                <h3
                  key={blockKey}
                  style={{
                    fontSize: "1.02rem",
                    margin: "6px 0 3px",
                    color: "var(--burgundy)",
                    fontWeight: 600,
                  }}
                >
                  {renderInlineString(block.text, blockKey)}
                </h3>
              )
            }
            return (
              <h4
                key={blockKey}
                style={{
                  fontSize: "0.9rem",
                  margin: "5px 0 2px",
                  color: "var(--wine)",
                  fontWeight: 600,
                }}
              >
                {renderInlineString(block.text, blockKey)}
              </h4>
            )
          }

          case "paragraph":
            return (
              <p
                key={blockKey}
                style={{
                  margin: "3px 0",
                  lineHeight: 1.55,
                  fontSize: "0.82rem",
                }}
              >
                {renderParagraphLines(block.lines, blockKey)}
              </p>
            )

          case "unordered-list":
            return (
              <ul
                key={blockKey}
                style={{
                  margin: "4px 0",
                  paddingLeft: "18px",
                  display: "grid",
                  gap: "3px",
                  fontSize: "0.82rem",
                  listStyleType: "disc",
                }}
              >
                {block.items.map((item, itemIdx) => (
                  <li
                    key={`${blockKey}-item-${itemIdx}`}
                    style={{ lineHeight: 1.5 }}
                  >
                    {renderInlineString(item, `${blockKey}-item-${itemIdx}`)}
                  </li>
                ))}
              </ul>
            )

          case "ordered-list":
            return (
              <ol
                key={blockKey}
                style={{
                  margin: "4px 0",
                  paddingLeft: "18px",
                  display: "grid",
                  gap: "3px",
                  fontSize: "0.82rem",
                  listStyleType: "decimal",
                }}
              >
                {block.items.map((item, itemIdx) => (
                  <li
                    key={`${blockKey}-item-${itemIdx}`}
                    style={{ lineHeight: 1.5 }}
                  >
                    {renderInlineString(item, `${blockKey}-item-${itemIdx}`)}
                  </li>
                ))}
              </ol>
            )

          case "table":
            return (
              <div
                key={blockKey}
                style={{
                  overflowX: "auto",
                  maxWidth: "100%",
                  margin: "8px 0",
                  borderRadius: "8px",
                  border: "1px solid var(--border)",
                  WebkitOverflowScrolling: "touch",
                }}
              >
                <table
                  style={{
                    width: "100%",
                    borderCollapse: "collapse",
                    fontSize: "0.78rem",
                    background: "white",
                    textAlign: "left",
                  }}
                >
                  <thead
                    style={{
                      background: "rgba(244, 220, 215, 0.55)",
                      borderBottom: "2px solid var(--border)",
                    }}
                  >
                    <tr>
                      {block.headers.map((header, hIdx) => (
                        <th
                          key={hIdx}
                          style={{
                            padding: "6px 10px",
                            color: "var(--wine)",
                            fontWeight: 600,
                            textAlign: block.alignments[hIdx] || "left",
                            whiteSpace: "nowrap",
                          }}
                        >
                          {renderInlineString(header, `${blockKey}-th-${hIdx}`)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {block.rows.map((row, rIdx) => (
                      <tr
                        key={rIdx}
                        style={{
                          borderBottom:
                            rIdx < block.rows.length - 1
                              ? "1px solid rgba(103, 34, 60, 0.08)"
                              : "none",
                          background:
                            rIdx % 2 === 0
                              ? "white"
                              : "rgba(255, 250, 248, 0.7)",
                        }}
                      >
                        {row.map((cell, cIdx) => (
                          <td
                            data-label={block.headers[cIdx] ?? "Detail"}
                            key={cIdx}
                            style={{
                              padding: "6px 10px",
                              color: "var(--wine)",
                              textAlign: block.alignments[cIdx] || "left",
                            }}
                          >
                            {bo1AyaSplitTableCellLines(cell).map(
                              (line, lineIndex) => (
                                <span
                                  key={`${blockKey}-td-${rIdx}-${cIdx}-line-${lineIndex}`}
                                >
                                  {lineIndex > 0 && <br />}
                                  {renderInlineString(
                                    line,
                                    `${blockKey}-td-${rIdx}-${cIdx}-line-${lineIndex}`,
                                  )}
                                </span>
                              ),
                            )}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )

          case "code-block":
            return (
              <pre
                key={blockKey}
                style={{
                  background: "rgba(65, 26, 43, 0.06)",
                  border: "1px solid var(--border)",
                  borderRadius: "6px",
                  padding: "8px 10px",
                  overflowX: "auto",
                  fontSize: "0.78rem",
                  margin: "6px 0",
                  fontFamily: "monospace",
                }}
              >
                <code>{block.code}</code>
              </pre>
            )

          case "blockquote":
            return (
              <blockquote
                key={blockKey}
                style={{
                  borderLeft: "3px solid var(--rose)",
                  paddingLeft: "10px",
                  margin: "6px 0",
                  color: "var(--taupe)",
                  fontStyle: "italic",
                  fontSize: "0.82rem",
                }}
              >
                {renderInlineString(block.text, blockKey)}
              </blockquote>
            )
        }
      })}
    </div>
  )
}
