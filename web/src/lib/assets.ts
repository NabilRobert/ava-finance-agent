// Assets (D51–D58, slice A3): the web's calls to /api/assets, the shapes they return, and
// whether the person has assets switched on, shared by the navigation, More, Account and the
// Assets page. Amounts are integers in minor units of the holding's own unit
// (lib/holdingUnits.ts); values (value, owned, owed, net) are whole home-currency units,
// worked out by Yosan when read (D54) and never added up here.
import { reactive } from 'vue'
import { ApiError, deleteJson, getJson, patchJson, postJson } from './api'
import type { CustomKind } from './customKinds'
import type { HoldingKind, HoldingSide } from './holdingKinds'
import type { Currency } from './money'
import type { Lang } from './preferences'
import { forgetOnSignOut } from './session'

export type ChoiceChannel = 'web' | 'bot'

export interface AssetsChoice {
  is_on: boolean
  notice_version: number // the current notice's version
  chosen_at: string | null // the newest choice (ISO), null when never chosen
  channel: ChoiceChannel | null
}

export interface AssetsNotice {
  version: number
  language: Lang
  text: string // Markdown, read like the agreement's (lib/agreement.ts)
}

// One holding's line in the total, as /aset and Ask also see it.
export interface WorthLine {
  holding_id: string
  side: HoldingSide
  kind: HoldingKind
  custom_kind_id: string | null // the person's own kind (D61); kind is then `other`
  name: string
  unit: string
  amount_minor: number // its own amount that day
  value: number | null // null: no price yet, left out of the total
  price: string | null // the price or rate used, a decimal string, per whole unit
  price_at: string | null
  price_source: string | null
  is_estimate: boolean // grown by the person's own yearly rate
  yearly_rate_bps: number | null
  is_stale: boolean
  is_liquid: boolean // counted as liquid (D95); always false for what is owed
  amount_on?: string | null // the day of the amount used, when Yosan sends it
}

export interface Worth {
  day: string
  home_currency: Currency
  owned: number
  owed: number
  net: number
  excluded: number // holdings without a price yet
  liquid: number // of `owned`, what can be spent now or sold within days (D95)
  not_liquid: number // the rest of `owned`
  lines: WorthLine[]
  custom_kinds: CustomKind[] // all the person's own kinds, so the lines can be named and drawn
  price_credit: string
}

export interface WorthPoint {
  day: string // a month's end, or today for the last
  owned: number
  owed: number
  net: number
  excluded: number
}

export interface WorthHistory {
  home_currency: Currency
  points: WorthPoint[]
}

export interface AmountRow {
  amount_id: string
  on_day: string
  amount_minor: number
  edited_at: string | null
}

export interface HoldingDetail {
  holding_id: string
  side: HoldingSide
  kind: HoldingKind
  custom_kind_id: string | null
  name: string
  description: string | null // the person's own note (A6)
  unit: string
  added_on: string
  changed_on: string
  closed_on: string | null
  yearly_rate_bps: number | null
  purchase_price_minor: number | null
  purchase_currency: string | null
  purchase_on: string | null
  is_liquid_chosen: boolean | null // its own liquid answer (D103); null: it follows its kind
  amounts: AmountRow[] // newest first
  line: WorthLine | null // today's line; null once closed
}

// What the Add form sends, and what the drawer may change (side and unit never change).
export interface HoldingExtras {
  description?: string
  purchase_price_minor?: number
  purchase_currency?: string
  purchase_on?: string
  yearly_rate_bps?: number
}
export interface NewHolding extends HoldingExtras {
  side: HoldingSide
  kind: HoldingKind
  custom_kind_id?: string // a custom kind's id, with kind `other` and a listed currency
  name: string
  unit: string
  amount_minor: number
}
// A null clears an optional field; one left out stays as it was.
export interface HoldingChange {
  name?: string
  kind?: HoldingKind
  custom_kind_id?: string | null // null: a fixed kind, so the link to a custom one goes
  description?: string | null
  purchase_price_minor?: number | null
  purchase_currency?: string | null
  purchase_on?: string | null
  yearly_rate_bps?: number | null
  is_liquid?: boolean | null // this holding alone (D103); null: it follows its kind again
}

export interface DeletionFacts {
  count: number
  since: string | null // the first holding's day
  delete_after: string | null // a pending deletion's moment (ISO); null when none
  would_delete_on: string // the day a deletion asked now would happen
}

const BASE = '/api/assets'
const holdingPath = (holdingId: string): string => `${BASE}/holdings/${holdingId}`

export const fetchNotice = (language: Lang) => getJson<AssetsNotice>(`${BASE}/notice`, { language })
export const fetchWorth = () => getJson<Worth>(`${BASE}/worth`)
export const fetchHistory = () => getJson<WorthHistory>(`${BASE}/history`)
export const fetchHolding = (holdingId: string) => getJson<HoldingDetail>(holdingPath(holdingId))
export const addHolding = (holding: NewHolding) => postJson<HoldingDetail>(`${BASE}/holdings`, holding)
export const changeHolding = (holdingId: string, change: HoldingChange) =>
  patchJson<HoldingDetail>(holdingPath(holdingId), change)
export const addAmount = (holdingId: string, row: { on_day: string; amount_minor: number }) =>
  postJson<HoldingDetail>(`${holdingPath(holdingId)}/amounts`, row)
export const fixAmount = (holdingId: string, amountId: string, row: { on_day: string; amount_minor: number }) =>
  patchJson<HoldingDetail>(`${holdingPath(holdingId)}/amounts/${amountId}`, row)
export const deleteAmount = (holdingId: string, amountId: string) =>
  deleteJson<HoldingDetail>(`${holdingPath(holdingId)}/amounts/${amountId}`)
export const closeHolding = (holdingId: string, closedOn: string) =>
  postJson<HoldingDetail>(`${holdingPath(holdingId)}/close`, { closed_on: closedOn })
export const fetchDeletion = () => getJson<DeletionFacts>(`${BASE}/deletion`)
export const askDeletion = () => postJson<{ delete_after: string; delete_on: string }>(`${BASE}/deletion`)
export const undoDeletion = () => deleteJson<{ cancelled: boolean }>(`${BASE}/deletion`)

// Yosan's answer to any holding call while assets are off (HTTP 403).
export const ASSETS_OFF = 'assets_off'
const NOT_FOUND = 404 // a holding that isn't this person's, or no longer is

// A holding gone elsewhere: deleted, or assets switched off, so asking again won't bring it back.
export function isHoldingGone(error: unknown): boolean {
  return error instanceof ApiError && (error.status === NOT_FOUND || error.reason === ASSETS_OFF)
}

// Whether assets are on, for every page that shows or offers them. Null until loaded (or when
// it couldn't be), which the navigation treats as off.
export const assetsState = reactive({
  choice: null as AssetsChoice | null,
})

export async function loadAssetsChoice(): Promise<void> {
  try {
    assetsState.choice = await getJson<AssetsChoice>(BASE)
  } catch {
    assetsState.choice = null // the pages still work; the Assets item waits for the next load
  }
}

// Switching on records the notice version the person was shown (D51); the server refuses a
// stale one. The choice is then read back for its time and channel.
export async function chooseAssets(isOn: boolean, noticeVersion: number): Promise<void> {
  await postJson(BASE, { is_on: isOn, notice_version: noticeVersion })
  assetsState.choice = await getJson<AssetsChoice>(BASE)
}

// Whether the last person had assets on is theirs, not the next person's.
forgetOnSignOut(() => {
  assetsState.choice = null
})
