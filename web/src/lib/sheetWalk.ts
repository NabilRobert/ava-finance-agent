// The connect walkthrough's script (A6a; boards SheetWalkIntro, SheetWalk1–4, SheetWalkChecking,
// SheetWalkRefused): what each step shows, and which step a refusal goes back to, so the
// person lands where the fix is. The words are i18n's (sheet.walk.*); Google's own button
// names are marked **like this** in them and shown bold (boldParts). Telegram walks the same
// script in src/bot/sheet_walk.py.
import type { SheetProblem } from './sheet'

export const WALK_STEPS = 4
export type WalkStep = 1 | 2 | 3 | 4
export type WalkPicture = 'empty' | 'share' | 'code' | 'copy'
export type WalkControl = 'address' | 'code' | 'link'

export interface WalkPage {
  key: 'new' | 'share' | 'code' | 'link' // its words: sheet.walk.pages.<key>
  picture: WalkPicture
  lines: number // how many numbered lines it has
  control?: { line: number; kind: WalkControl } // shown under that line
  hasAppHint: boolean // a line for the Google Sheets phone app
}

export const WALK_PAGES: Record<WalkStep, WalkPage> = {
  1: { key: 'new', picture: 'empty', lines: 3, hasAppHint: false },
  2: { key: 'share', picture: 'share', lines: 4, control: { line: 2, kind: 'address' }, hasAppHint: true },
  3: { key: 'code', picture: 'code', lines: 3, control: { line: 2, kind: 'code' }, hasAppHint: false },
  4: { key: 'link', picture: 'copy', lines: 3, control: { line: 3, kind: 'link' }, hasAppHint: true },
}

// Where each refusal is fixed (the walkthrough spec's table).
export const REFUSAL_STEP: Record<SheetProblem, WalkStep> = {
  cant_open: 2,
  viewer_only: 2,
  wrong_code: 3,
  code_expired: 3,
  not_empty: 1,
  not_a_sheets_link: 4,
  google_busy: 4,
  too_many_tries: 4,
}

// "Sudah, periksa lagi" checks the same link once the person has fixed the step. A sheet that
// isn't empty can't be fixed: a new one goes through every step again.
export function canRecheck(problem: SheetProblem): boolean {
  const step = REFUSAL_STEP[problem]
  return step < WALK_STEPS && problem !== 'not_empty'
}

export interface TextPart {
  text: string
  isBold: boolean
}

// "Ketuk **Bagikan (Share)** di kanan atas." → plain, bold, plain.
export function boldParts(line: string): TextPart[] {
  const parts: TextPart[] = []
  line.split('**').forEach((text, index) => {
    if (text) parts.push({ text, isBold: index % 2 === 1 })
  })
  return parts
}
