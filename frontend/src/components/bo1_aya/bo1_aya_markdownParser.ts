export type MarkdownBlock = { type: "heading"; level: number; text: string } | {
  type: "paragraph"
  lines: string[]
} | { type: "unordered-list"; items: string[] } | {
  type: "ordered-list"
  items: string[]
} | {
  type: "table"
  headers: string[]
  alignments: ("left" | "center" | "right")[]
  rows: string[][]
} | { type: "code-block"; language?: string; code: string } | {
  type: "blockquote"
  text: string
}

export type InlineToken = { type: "text"; text: string } | {
  type: "bold"
  children: InlineToken[]
} | { type: "italic"; children: InlineToken[] } | {
  type: "bold-italic"
  children: InlineToken[]
} | { type: "code"; text: string } | {
  type: "link"
  href: string | null
  text: string
}

/**
 * Filter out dangerous URL schemes (javascript:, data:, vbscript:, file:).
 * Only allow http:, https:, mailto:, tel:, or relative paths / anchors.
 */
export function bo1AyaSanitizeUrl(rawUrl: string): string | null {
  const trimmed = rawUrl.trim()
  if (/^(javascript|data|vbscript|file):/i.test(trimmed)) {
    return null
  }
  if (/^(https?:|mailto:|tel:|\/|#)/i.test(trimmed)) {
    return trimmed
  }
  return null
}

/**
 * Tokenize inline Markdown elements: bold, italic, code, links.
 * All HTML is treated as literal plain text to prevent script execution.
 */
export function bo1AyaParseInline(text: string): InlineToken[] {
  const tokens: InlineToken[] = []
  let cursor = 0
  const len = text.length

  const tokenRegex =
    /(`[^`]+`|\*\*\*[^*]+\*\*\*|___[^_]+___|\*\*[^*]+\*\*|__[^_]+__|\*[^*]+\*|(?<!\w)_[^_]+_(?!\w)|\[[^\]]+\]\([^)]+\))/g

  let match: RegExpExecArray | null
  while ((match = tokenRegex.exec(text)) !== null) {
    const matchIndex = match.index
    if (matchIndex > cursor) {
      tokens.push({ type: "text", text: text.slice(cursor, matchIndex) })
    }

    const fullMatch = match[0]
    if (fullMatch.startsWith("`") && fullMatch.endsWith("`")) {
      tokens.push({ type: "code", text: fullMatch.slice(1, -1) })
    } else if (
      (fullMatch.startsWith("***") && fullMatch.endsWith("***")) ||
      (fullMatch.startsWith("___") && fullMatch.endsWith("___"))
    ) {
      const inner = fullMatch.slice(3, -3)
      tokens.push({ type: "bold-italic", children: bo1AyaParseInline(inner) })
    } else if (
      (fullMatch.startsWith("**") && fullMatch.endsWith("**")) ||
      (fullMatch.startsWith("__") && fullMatch.endsWith("__"))
    ) {
      const inner = fullMatch.slice(2, -2)
      tokens.push({ type: "bold", children: bo1AyaParseInline(inner) })
    } else if (
      (fullMatch.startsWith("*") && fullMatch.endsWith("*")) ||
      (fullMatch.startsWith("_") && fullMatch.endsWith("_"))
    ) {
      const inner = fullMatch.slice(1, -1)
      tokens.push({ type: "italic", children: bo1AyaParseInline(inner) })
    } else if (fullMatch.startsWith("[")) {
      const linkMatch = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(fullMatch)
      if (linkMatch) {
        const linkText = linkMatch[1]
        const rawHref = linkMatch[2]
        const safeHref = bo1AyaSanitizeUrl(rawHref)
        tokens.push({ type: "link", href: safeHref, text: linkText })
      } else {
        tokens.push({ type: "text", text: fullMatch })
      }
    } else {
      tokens.push({ type: "text", text: fullMatch })
    }

    cursor = matchIndex + fullMatch.length
  }

  if (cursor < len) {
    tokens.push({ type: "text", text: text.slice(cursor) })
  }

  return tokens
}

/** Only Markdown table cells may use the common LLM <br> separator.
 * Treat every other HTML tag as literal text; React still escapes it.
 */
export function bo1AyaSplitTableCellLines(cell: string): string[] {
  return cell.split(/<br\s*\/?\s*>/i)
}

function splitTableRow(rowLine: string): string[] {
  let clean = rowLine.trim()
  if (clean.startsWith("|")) clean = clean.slice(1)
  if (clean.endsWith("|")) clean = clean.slice(0, -1)
  return clean.split("|").map((cell) => cell.trim())
}

const TABLE_DELIMITER_REGEX = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|?\s*$/
const ID_HEADER_REGEX =
  /^\s*(?:id|id[_\s]+du[_\s]+v[êe]tement|garment[_\s]+id|identifiant|uuid|id_v[êe]tement)\s*$/i
const UUID_REGEX =
  /\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/gi
const ID_PAREN_REGEX =
  /\s*\((?:identifiant|id|garment_id|uuid)?\s*[:=]?\s*[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\)/gi
const ID_PREFIX_REGEX =
  /\b(?:pour\s+)?(?:l'|le\s+)?(?:identifiant|garment_id|uuid|id)\s*[:=]?\s*[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/gi

/**
 * Filter out technical UUIDs, database IDs and table ID columns from user-facing Markdown.
 */
export function bo1AyaFilterTechnicalIds(content: string): string {
  if (!content) return ""

  const lines = content.split(/\r?\n/)
  const resultLines: string[] = []
  let i = 0
  const n = lines.length

  while (i < n) {
    const line = lines[i]
    if (
      line.includes("|") &&
      i + 1 < n &&
      TABLE_DELIMITER_REGEX.test(lines[i + 1])
    ) {
      const headerCells = splitTableRow(line)
      const idIndices = new Set(
        headerCells
          .map((cell, idx) => (ID_HEADER_REGEX.test(cell) ? idx : -1))
          .filter((idx) => idx >= 0),
      )

      if (idIndices.size > 0 && headerCells.length > idIndices.size) {
        const filterRow = (rowLine: string) => {
          const trimmed = rowLine.trim()
          const leading = trimmed.startsWith("|")
          const trailing = trimmed.endsWith("|")
          const cells = splitTableRow(rowLine)
          const kept = cells.filter((_, idx) => !idIndices.has(idx))
          let joined = kept.join(" | ")
          if (leading) joined = "| " + joined
          if (trailing) joined = joined + " |"
          return joined
        }

        resultLines.push(filterRow(line))
        resultLines.push(filterRow(lines[i + 1]))
        i += 2
        while (i < n && lines[i].includes("|") && lines[i].trim() !== "") {
          resultLines.push(filterRow(lines[i]))
          i++
        }
        continue
      }
    }

    resultLines.push(line)
    i++
  }

  let cleaned = resultLines.join("\n")
  cleaned = cleaned.replace(ID_PAREN_REGEX, "")
  cleaned = cleaned.replace(ID_PREFIX_REGEX, "")
  cleaned = cleaned.replace(UUID_REGEX, "")
  cleaned = cleaned.replace(/\(\s*\)/g, "")
  cleaned = cleaned.replace(/[ \t]{2,}/g, " ")
  cleaned = cleaned.replace(/[ \t]+([.,])/g, "$1")

  return cleaned.trim()
}

/**
 * Parses block elements from raw Markdown: headings, code blocks, tables, lists, blockquotes, paragraphs.
 */
export function bo1AyaParseMarkdownBlocks(content: string): MarkdownBlock[] {
  const cleanContent = bo1AyaFilterTechnicalIds(content)
  const blocks: MarkdownBlock[] = []
  const lines = cleanContent.split(/\r?\n/)
  let i = 0

  while (i < lines.length) {
    const line = lines[i]
    const trimmed = line.trim()

    // 1. Skip empty lines
    if (!trimmed) {
      i++
      continue
    }

    // 2. Fenced code block
    if (trimmed.startsWith("```")) {
      const language = trimmed.slice(3).trim() || undefined
      const codeLines: string[] = []
      i++
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i])
        i++
      }
      if (i < lines.length && lines[i].trim().startsWith("```")) {
        i++
      }
      blocks.push({ type: "code-block", language, code: codeLines.join("\n") })
      continue
    }

    // 3. Headings (# H1, ## H2, etc.)
    const headingMatch = /^(#{1,6})\s+(.+)$/.exec(trimmed)
    if (headingMatch) {
      blocks.push({
        type: "heading",
        level: headingMatch[1].length,
        text: headingMatch[2].trim(),
      })
      i++
      continue
    }

    // 4. Blockquote (> quote)
    if (trimmed.startsWith(">")) {
      const quoteLines: string[] = []
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ""))
        i++
      }
      blocks.push({ type: "blockquote", text: quoteLines.join("\n") })
      continue
    }

    // 5. Tables: header row + delimiter row
    if (
      trimmed.includes("|") &&
      i + 1 < lines.length &&
      TABLE_DELIMITER_REGEX.test(lines[i + 1])
    ) {
      const headers = splitTableRow(line)
      const delimiterRow = splitTableRow(lines[i + 1])
      const alignments = delimiterRow.map((cell) => {
        const c = cell.trim()
        if (c.startsWith(":") && c.endsWith(":")) return "center" as const
        if (c.endsWith(":")) return "right" as const
        return "left" as const
      })

      i += 2
      const rows: string[][] = []
      while (
        i < lines.length &&
        lines[i].trim().includes("|") &&
        lines[i].trim() !== ""
      ) {
        rows.push(splitTableRow(lines[i]))
        i++
      }

      blocks.push({ type: "table", headers, alignments, rows })
      continue
    }

    // 6. Unordered list (- item, * item, + item)
    if (/^\s*[-*+]\s+/.test(line)) {
      const items: string[] = []
      while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
        items.push(lines[i].trim().replace(/^[-*+]\s+/, ""))
        i++
      }
      blocks.push({ type: "unordered-list", items })
      continue
    }

    // 7. Ordered list (1. item, 2. item)
    if (/^\s*\d+\.\s+/.test(line)) {
      const items: string[] = []
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, ""))
        i++
      }
      blocks.push({ type: "ordered-list", items })
      continue
    }

    // 8. Regular paragraph (collect contiguous lines until blank line or another block)
    const paragraphLines: string[] = []
    while (i < lines.length) {
      const current = lines[i]
      const curTrimmed = current.trim()
      if (!curTrimmed) break
      if (curTrimmed.startsWith("```")) break
      if (/^#{1,6}\s+/.test(curTrimmed)) break
      if (curTrimmed.startsWith(">")) break
      if (/^\s*[-*+]\s+/.test(current)) break
      if (/^\s*\d+\.\s+/.test(current)) break
      if (
        curTrimmed.includes("|") &&
        i + 1 < lines.length &&
        TABLE_DELIMITER_REGEX.test(lines[i + 1])
      )
        break

      paragraphLines.push(current)
      i++
    }

    if (paragraphLines.length > 0) {
      blocks.push({ type: "paragraph", lines: paragraphLines })
    }
  }

  return blocks
}
