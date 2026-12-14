// Yosan's answer, read from its markdown into blocks the Ask page draws as Vue elements.
//
// The model writes markdown (bold, lists, entries as "- Fore | 3 Dec | Rp38.000"). It is
// parsed with markdown-it, the same parser the Telegram bot uses (markdown-it-py), and
// turned into plain data: paragraphs, lists, tables. The page draws those itself, so no
// HTML from the answer ever reaches the page. A list of figures becomes a table
// (answerFigures.ts). While the answer streams in, what is still being written is held
// back: a citation, a list line or table row, an unclosed `**`.

import MarkdownIt, { type Token } from 'markdown-it'
import cjkFriendly from 'markdown-it-cjk-friendly'
import { type DayStyle, amountColumns, figureRow, hasDays, localDay, withSameColumns } from './answerFigures'
import { withoutCitations } from './citations'
import type { Lang } from './preferences'

export interface Inline {
  text: string
  isBold: boolean
  isItalic: boolean
  isCode: boolean
}

export interface ListItem {
  marker: string // "•", or "1." in a numbered list
  depth: number // 0 at the top; a nested item is indented
  parts: Inline[]
}

export type AnswerBlock =
  | { kind: 'paragraph'; parts: Inline[] }
  | { kind: 'list'; items: ListItem[] }
  | { kind: 'table'; header: string[] | null; rows: string[][]; isAmount: boolean[] }
  | { kind: 'code'; text: string }

// The table's column headers in the page's language, for a list of entries with days.
export type EntryHeader = [entry: string, date: string, amount: string]

const UNFINISHED_CITATION =
  /\s*\[(?:e(?:n(?:t(?:r(?:y(?::[0-9a-fA-F-]{0,35})?)?)?)?)?|h(?:o(?:l(?:d(?:i(?:n(?:g(?::[0-9a-fA-F-]{0,35})?)?)?)?)?)?)?)?$/
const LIST_OR_TABLE_LINE = /^\s*(?:[-*+]|\d+[.)]|\|)(?:\s|$)/
const PAIRED_MARKS = ['**', '~~', '`']

// cjkFriendly: plain markdown won't bold "食費は**¥3,050**です" (no spaces around the **), and
// Japanese never has them.
const markdown = new MarkdownIt('commonmark', { html: false }).enable(['table', 'strikethrough']).use(cjkFriendly)

// isNumericDays: a phone's narrow table writes its days as "05/12/26" (DayStyle).
export function answerBlocks(
  answer: string,
  header: EntryHeader,
  lang: Lang,
  isDone = true,
  isNumericDays = false,
): AnswerBlock[] {
  const days: DayStyle = { lang, isNumeric: isNumericDays }
  const text = isDone ? withoutCitations(answer) : withoutUnfinished(answer)
  const tokens = markdown.parse(text, {})
  const blocks: AnswerBlock[] = []
  let index = 0
  while (index < tokens.length) {
    const end = closing(tokens, index)
    const block = blockAt(tokens.slice(index, end + 1), header, days)
    if (block) blocks.push(block)
    index = end + 1
  }
  return blocks
}

// The streamed answer so far, without what is still being written.
function withoutUnfinished(answer: string): string {
  const lines = answer.replace(UNFINISHED_CITATION, '').split('\n')
  if (LIST_OR_TABLE_LINE.test(lines[lines.length - 1] ?? '')) lines.pop()
  let last = lines.pop() ?? ''
  for (const mark of PAIRED_MARKS) {
    if (last.split(mark).length % 2 === 0) last = last.slice(0, last.lastIndexOf(mark))
  }
  return withoutCitations([...lines, last].join('\n'))
}

// The index of the token closing tokens[start] (itself, for a token that closes nothing).
function closing(tokens: Token[], start: number): number {
  const token = tokens[start]
  if (!token || token.nesting !== 1) return start
  const closingType = token.type.replace('_open', '_close')
  for (let index = start + 1; index < tokens.length; index++) {
    if (tokens[index]?.type === closingType && tokens[index]?.level === token.level) return index
  }
  return tokens.length - 1
}

function blockAt(tokens: Token[], header: EntryHeader, days: DayStyle): AnswerBlock | null {
  const first = tokens[0]
  if (!first) return null
  if (first.type === 'table_open') return markdownTable(tokens)
  if (first.type === 'bullet_list_open' || first.type === 'ordered_list_open')
    return listOrFigures(tokens, header, days)
  if (first.type === 'fence' || first.type === 'code_block') return { kind: 'code', text: first.content.trimEnd() }
  const inline = tokens.find((token) => token.type === 'inline')
  return inline ? { kind: 'paragraph', parts: inlineParts(inline) } : null
}

function listOrFigures(tokens: Token[], header: EntryHeader, days: DayStyle): AnswerBlock {
  const isFlat = !tokens.slice(1).some((token) => token.type.endsWith('list_open'))
  const lines = tokens.filter((token) => token.type === 'inline').map((token) => plain(token))
  const rows = lines.map(figureRow)
  if (tokens[0]?.type === 'bullet_list_open' && isFlat && rows.every((row) => row !== null)) {
    return figuresTable(rows as string[][], header, days)
  }
  return { kind: 'list', items: listItems(tokens) }
}

function figuresTable(rows: string[][], header: EntryHeader, days: DayStyle): AnswerBlock {
  const sameColumns = withSameColumns(rows)
  const hasDayColumn = hasDays(rows)
  const shown = hasDayColumn
    ? sameColumns.map(([name = '', day = '', amount = '']) => [name, localDay(day, days), amount])
    : sameColumns
  return { kind: 'table', header: hasDayColumn ? [...header] : null, rows: shown, isAmount: amountColumns(shown) }
}

function markdownTable(tokens: Token[]): AnswerBlock {
  const rows: string[][] = []
  for (const token of tokens) {
    if (token.type === 'tr_open') rows.push([])
    if (token.type === 'inline') rows[rows.length - 1]?.push(plain(token))
  }
  const [header = null, ...body] = rows
  return { kind: 'table', header, rows: body, isAmount: amountColumns(body) }
}

function listItems(tokens: Token[]): ListItem[] {
  const items: ListItem[] = []
  const numbering: number[] = [] // one counter per open list; 0 for a bullet list
  for (const token of tokens) {
    if (token.type === 'bullet_list_open') numbering.push(0)
    if (token.type === 'ordered_list_open') numbering.push(Number(token.attrGet('start') ?? 1))
    if (token.type.endsWith('list_close')) numbering.pop()
    if (token.type !== 'inline') continue
    const depth = numbering.length - 1
    const number = numbering[depth] ?? 0
    if (number > 0) numbering[depth] = number + 1
    items.push({ marker: number > 0 ? `${number}.` : '•', depth, parts: inlineParts(token) })
  }
  return items
}

function plain(token: Token): string {
  return (token.children ?? []).map((child) => child.content).join('')
}

// Bold, italics and code; a link shows its words only, never its address.
function inlineParts(token: Token): Inline[] {
  const parts: Inline[] = []
  const open = { isBold: false, isItalic: false }
  for (const child of token.children ?? []) {
    followMarks(child, open)
    const text = child.type === 'softbreak' || child.type === 'hardbreak' ? '\n' : child.content
    if (child.nesting === 0 && text) parts.push({ text, ...open, isCode: child.type === 'code_inline' })
  }
  return parts
}

// Whether bold and italics are open once this token is passed.
function followMarks(child: Token, open: { isBold: boolean; isItalic: boolean }): void {
  if (child.type.startsWith('strong_')) open.isBold = child.nesting === 1
  if (child.type.startsWith('em_')) open.isItalic = child.nesting === 1
}
