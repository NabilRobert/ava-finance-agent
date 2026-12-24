// Ava's user agreement (D35): fetching it, accepting it, and reading its text into blocks.
//
// The text is Markdown kept in Ava (src/ava/agreement/texts/) and uses four things only:
// headings, paragraphs, "- " lists (continued on indented lines) and **bold**. Reading
// those into typed blocks lets Vue render them as elements, never as HTML from a string,
// and needs no Markdown library for a file this repo writes itself.
import { onMounted, ref, watch, type Ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { getJson, postJson } from './api'
import { savedStyle, type Lang } from './preferences'

export interface Agreement {
  version: number
  language: Lang
  text: string
}

export type Block =
  | { kind: 'heading'; level: number; text: string }
  | { kind: 'paragraph'; text: string }
  | { kind: 'list'; items: string[] }

export interface Span {
  text: string
  isBold: boolean
}

const HEADING = /^(#{1,3}) (.+)$/
const LIST_ITEM = '- '
const CONTINUATION = '  ' // a list item's next line is indented by two spaces
const BOLD = /\*\*(.+?)\*\*/g

export function fetchAgreement(language: string): Promise<Agreement> {
  return getJson<Agreement>('/api/agreement', { language })
}

interface ShownAgreement {
  agreement: Ref<Agreement | null>
  problem: Ref<string>
  load: () => Promise<void>
}

// The agreement in the interface language: loaded on mount and again when the language changes.
export function useAgreement(): ShownAgreement {
  const { t, locale } = useI18n()
  const agreement = ref<Agreement | null>(null)
  const problem = ref('')
  async function load(): Promise<void> {
    try {
      agreement.value = await fetchAgreement(locale.value)
      problem.value = ''
    } catch {
      problem.value = t('agreement.unavailable')
    }
  }

  onMounted(load)
  watch(locale, load)
  return { agreement, problem, load }
}

// The theme goes too: a web sign-up's welcome email takes its look (D99).
export function acceptAgreement(version: number): Promise<{ status?: string }> {
  return postJson('/api/agreement', { version, style: savedStyle() })
}

export function readAgreement(markdown: string): Block[] {
  const blocks: Block[] = []
  let paragraph: string[] = []
  let items: string[] = []
  const finishParagraph = (): void => {
    if (paragraph.length) blocks.push({ kind: 'paragraph', text: paragraph.join(' ') })
    paragraph = []
  }
  const finishList = (): void => {
    if (items.length) blocks.push({ kind: 'list', items })
    items = []
  }
  for (const line of markdown.split('\n')) {
    const [, hashes, title] = HEADING.exec(line.trim()) ?? []
    if (hashes && title) {
      finishParagraph()
      finishList()
      blocks.push({ kind: 'heading', level: hashes.length, text: title })
    } else if (line.startsWith(LIST_ITEM)) {
      finishParagraph()
      items.push(line.slice(LIST_ITEM.length).trim())
    } else if (items.length && line.startsWith(CONTINUATION) && line.trim()) {
      items[items.length - 1] += ` ${line.trim()}`
    } else if (!line.trim()) {
      finishParagraph()
      finishList()
    } else {
      finishList()
      paragraph.push(line.trim())
    }
  }
  finishParagraph()
  finishList()
  return blocks
}

// "Ava keeps **your entries**" → plain and bold pieces, in order.
export function spansOf(text: string): Span[] {
  const spans: Span[] = []
  let shown = 0
  for (const match of text.matchAll(BOLD)) {
    if (match.index > shown) spans.push({ text: text.slice(shown, match.index), isBold: false })
    spans.push({ text: match[1] ?? '', isBold: true })
    shown = match.index + match[0].length
  }
  if (shown < text.length) spans.push({ text: text.slice(shown), isBold: false })
  return spans
}

export interface OutlinePart {
  id: string
  text: string
  sections: { id: string; text: string }[]
}

// "Bagian 1: Ketentuan penggunaan" → "bagian-1-ketentuan-penggunaan": an anchor for a heading.
export function headingId(text: string): string {
  return text
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[^\p{L}\p{N}]+/gu, '-')
    .replace(/^-|-$/g, '')
}

// The terms' table of contents (board Terms): each part (## heading) with its sections (###).
export function outlineOf(markdown: string): OutlinePart[] {
  const parts: OutlinePart[] = []
  for (const block of readAgreement(markdown)) {
    if (block.kind !== 'heading') continue
    const entry = { id: headingId(block.text), text: block.text }
    if (block.level === 2) parts.push({ ...entry, sections: [] })
    else if (block.level === 3) parts.at(-1)?.sections.push(entry)
  }
  return parts
}
