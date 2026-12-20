// The Add form and the drawer's fields (boards AsetAdd, AsetAddError, AsetDrawer): what the
// person typed, checked field by field before it is sent, and Yosan's own refusals mapped to
// the field they are about. The checks mirror the server's (src/ava/holdings/confirm.py), so
// most mistakes are caught here; the server still has the last word.
import { i18n } from '@/i18n'
import { ApiError } from './api'
import type { HoldingChange, HoldingDetail, HoldingExtras, NewHolding } from './assets'
import { choiceOf, isFixedChoice } from './customKinds'
import { failureMessage } from './failure'
import { HOLDING_KINDS, METAL_OF_KIND, isPricedKind, type HoldingKind, type HoldingSide } from './holdingKinds'
import { inputFromMinor, minorFromInput, unitOf, unitsForKind } from './holdingUnits'
import type { Lang } from './preferences'

export const MAX_NAME_LENGTH = 200 // the server's column (holdings.name)
export const MAX_DESCRIPTION_LENGTH = 500 // the server's column (holdings.description)
export const MAX_RATE_PERCENT = 50 // the person's own rate, −50% to +50% a year (AS21)
export const MAX_HOLDINGS = 100 // open holdings per person (AS26)
const BASIS_POINTS = 100 // in a percent
// Characters as Yosan counts them (Python, Postgres): an emoji is one, not two UTF-16 units.
const characterCount = (text: string): number => [...text].length
const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/
// The limits every message about them is given, so no number is typed into a message.
export const LIMITS = {
  max: MAX_RATE_PERCENT,
  n: MAX_HOLDINGS,
  length: MAX_NAME_LENGTH,
  descriptionLength: MAX_DESCRIPTION_LENGTH,
}

export interface ExtrasForm {
  description: string // the person's own note, "Keterangan" (A6)
  purchasePrice: string
  purchaseCurrency: string
  purchaseOn: string
  yearlyRate: string
}
export interface HoldingForm extends ExtrasForm {
  side: HoldingSide
  kind: HoldingKind | ''
  customKindId: string // a custom kind's id (D61), with kind `other`; '' for a fixed kind
  name: string
  unit: string
  amount: string
}
export interface ChangeForm extends ExtrasForm {
  name: string
  kind: HoldingKind
  customKindId: string
}

export type FormField =
  'kind' | 'name' | 'unit' | 'amount' | 'description' | 'purchasePrice' | 'purchaseOn' | 'yearlyRate'
export type FieldErrors = Partial<Record<FormField, string>> // message keys

export function emptyForm(home: string): HoldingForm {
  const extras = { description: '', purchasePrice: '', purchaseCurrency: home, purchaseOn: '', yearlyRate: '' }
  return { side: 'owned', kind: '', customKindId: '', name: '', unit: home, amount: '', ...extras }
}

// Picking a kind keeps the unit when it fits, else the home currency when it fits; gold and
// silver take their metal, foreign currency a currency other than the home one. A priced
// kind has no yearly rate.
export function withKind(form: HoldingForm, kind: HoldingKind, home: string): HoldingForm {
  const units = unitsForKind(kind, home, METAL_OF_KIND[kind])
  const fallback = units.includes(home) ? home : (units[0] ?? home)
  const unit = units.includes(form.unit) ? form.unit : fallback
  return { ...form, kind, customKindId: '', unit, yearlyRate: isPricedKind(kind) ? '' : form.yearlyRate }
}

// A picker's choice (a fixed kind, or a custom kind's id) on the Add form. A custom kind is
// valued by hand like `other`, so it keeps a listed currency, as `other` does.
export function withChoice(form: HoldingForm, choice: string, home: string): HoldingForm {
  if (isFixedChoice(choice)) return withKind(form, choice, home)
  return { ...withKind(form, 'other', home), customKindId: choice }
}

// The same in the drawer, where the unit never changes: the picker only offers what fits it.
export function changeChoice(form: ChangeForm, choice: string): ChangeForm {
  if (isFixedChoice(choice)) return { ...form, kind: choice, customKindId: '' }
  return { ...form, kind: 'other', customKindId: choice }
}

// Switching between owned and owed keeps the kind only when the new side offers it.
export function withSide(form: HoldingForm, side: HoldingSide, offered: readonly string[]): HoldingForm {
  const choice = form.kind ? choiceOf({ kind: form.kind, custom_kind_id: form.customKindId }) : ''
  return offered.includes(choice) ? { ...form, side } : { ...form, side, kind: '', customKindId: '' }
}

// The drawer's fields, filled from the holding as it is.
export function changeFormOf(detail: HoldingDetail, home: string, lang: Lang): ChangeForm {
  const currency = detail.purchase_currency ?? (unitOf(detail.unit).isMetal ? home : detail.unit)
  const paid = detail.purchase_price_minor
  return {
    name: detail.name,
    kind: detail.kind,
    customKindId: detail.custom_kind_id ?? '',
    description: detail.description ?? '',
    purchasePrice: paid === null ? '' : inputFromMinor(paid, currency, lang),
    purchaseCurrency: currency,
    purchaseOn: detail.purchase_on ?? '',
    yearlyRate: detail.yearly_rate_bps === null ? '' : String(detail.yearly_rate_bps / BASIS_POINTS),
  }
}

// The kinds a holding may change to without changing its unit, which never changes: a
// metal stays its metal; a currency may be any other kind, foreign currency only if not home.
export function kindsForUnit(unit: string, home: string): HoldingKind[] {
  return HOLDING_KINDS.filter((kind) => unitsForKind(kind, home, METAL_OF_KIND[kind]).includes(unit))
}

// "+8", "−15", "8,5" (percent a year) → basis points; null for anything else.
export function rateFromInput(text: string): number | null {
  const plain = text.trim().replace('−', '-').replace(',', '.').replace(/\s|%/g, '')
  if (!/^[+-]?\d+(\.\d{1,2})?$/.test(plain)) return null
  return Math.round(Number(plain) * BASIS_POINTS)
}

interface Checked<T> {
  errors: FieldErrors
  value: T
}

function checkRate(text: string, kind: string): Checked<number | undefined> {
  if (!text.trim() || isPricedKind(kind)) return { errors: {}, value: undefined }
  const bps = rateFromInput(text)
  const isInRange = bps !== null && Math.abs(bps) <= MAX_RATE_PERCENT * BASIS_POINTS
  return isInRange ? { errors: {}, value: bps } : { errors: { yearlyRate: 'assets.errors.rate' }, value: undefined }
}

// The optional description, purchase price, its currency and date, and the yearly rate:
// only what was filled in.
export function checkExtras(extras: ExtrasForm, kind: string, lang: Lang): Checked<HoldingExtras> {
  const errors: FieldErrors = {}
  const value: HoldingExtras = {}
  const description = extras.description.trim()
  if (characterCount(description) > MAX_DESCRIPTION_LENGTH) errors.description = 'assets.errors.description'
  else if (description) value.description = description
  if (extras.purchasePrice.trim()) {
    const price = minorFromInput(extras.purchasePrice, extras.purchaseCurrency, lang)
    if (price === null) errors.purchasePrice = 'assets.errors.price'
    else Object.assign(value, { purchase_price_minor: price, purchase_currency: extras.purchaseCurrency })
  }
  if (extras.purchaseOn) {
    if (ISO_DAY.test(extras.purchaseOn)) value.purchase_on = extras.purchaseOn
    else errors.purchaseOn = 'assets.errors.date'
  }
  const rate = checkRate(extras.yearlyRate, kind)
  if (rate.value !== undefined) value.yearly_rate_bps = rate.value
  return { errors: { ...errors, ...rate.errors }, value }
}

function checkName(name: string): FieldErrors {
  const trimmed = name.trim()
  return trimmed && characterCount(trimmed) <= MAX_NAME_LENGTH ? {} : { name: 'assets.errors.name' }
}

// The whole Add form: the errors to show, or the holding to send when there are none.
export function checkNewHolding(form: HoldingForm, lang: Lang): Checked<NewHolding | null> {
  const amount = minorFromInput(form.amount, form.unit, lang)
  const errors: FieldErrors = { ...checkName(form.name) }
  if (!form.kind) errors.kind = 'assets.errors.kind'
  if (amount === null) errors.amount = 'assets.errors.amount'
  const extras = checkExtras(form, form.kind, lang)
  Object.assign(errors, extras.errors)
  if (Object.keys(errors).length || !form.kind || amount === null) return { errors, value: null }
  const base = { side: form.side, kind: form.kind, name: form.name.trim(), unit: form.unit, amount_minor: amount }
  const custom = form.customKindId ? { custom_kind_id: form.customKindId } : {}
  return { errors, value: { ...base, ...custom, ...extras.value } }
}

// Every drawer field as Yosan takes it. An optional field left empty is null, which clears
// it (a rate taken away). A priced kind has a null rate too: Yosan keeps a rate left out,
// and refuses one on a priced kind.
function changeOf(form: ChangeForm, lang: Lang): Checked<HoldingChange | null> {
  const extras = checkExtras(form, form.kind, lang)
  const errors = { ...checkName(form.name), ...extras.errors }
  if (Object.keys(errors).length) return { errors, value: null }
  const cleared: HoldingChange = {
    description: null,
    purchase_price_minor: null,
    purchase_currency: null,
    purchase_on: null,
    yearly_rate_bps: null,
  }
  const kind = { kind: form.kind, custom_kind_id: form.customKindId || null }
  return { errors, value: { name: form.name.trim(), ...kind, ...cleared, ...extras.value } }
}

// Fields sent together when either changes: a kind with its custom kind, a price with its currency.
const CHANGE_GROUPS: readonly (keyof HoldingChange)[][] = [
  ['name'],
  ['kind', 'custom_kind_id'],
  ['description'],
  ['purchase_price_minor', 'purchase_currency'],
  ['purchase_on'],
  ['yearly_rate_bps'],
]

function changedOnly(after: HoldingChange, before: HoldingChange): HoldingChange {
  const changed: HoldingChange = {}
  for (const group of CHANGE_GROUPS) {
    if (group.some((field) => after[field] !== before[field])) {
      Object.assign(changed, Object.fromEntries(group.map((field) => [field, after[field]])))
    }
  }
  return changed
}

// The drawer's change: only the fields that differ from `loaded`, the fields as the drawer
// filled them. One changed elsewhere meanwhile (a Telegram edit) is left as Yosan has it,
// not put back. If the loaded fields don't pass the checks, every field is sent.
export function checkChange(form: ChangeForm, loaded: ChangeForm, lang: Lang): Checked<HoldingChange | null> {
  const checked = changeOf(form, lang)
  const before = changeOf(loaded, lang).value
  if (!checked.value || !before) return checked
  return { errors: checked.errors, value: changedOnly(checked.value, before) }
}

// The checks' message keys in words, for the fields to show.
export function errorWords(errors: FieldErrors): FieldErrors {
  const words: FieldErrors = {}
  for (const [field, key] of Object.entries(errors)) words[field as FormField] = i18n.global.t(key, LIMITS)
  return words
}

// Yosan's refusals (HTTP 422 reasons, or a refusal like too_many_holdings, 409), by what they're about.
const REASONS: Record<string, { field?: FormField; key: string }> = {
  unknown_unit: { field: 'unit', key: 'assets.errors.unknownUnit' },
  sensitive_number: { key: 'assets.errors.sensitiveNumber' }, // the name or the description
  rate_on_a_priced_holding: { field: 'yearlyRate', key: 'assets.errors.ratePriced' },
  rate_out_of_range: { field: 'yearlyRate', key: 'assets.errors.rate' },
  unit_not_for_kind: { field: 'unit', key: 'assets.errors.unitNotForKind' },
  kind_not_for_side: { field: 'kind', key: 'assetKinds.problems.kind_not_for_side' },
  unknown_kind: { field: 'kind', key: 'assetKinds.problems.unknown_kind' },
  too_many_holdings: { key: 'assets.errors.tooMany' },
  last_amount: { key: 'assets.errors.lastAmount' },
  closed_before_added: { key: 'assets.errors.closedBeforeAdded' },
  back_dated: { key: 'assets.errors.backDated' },
  in_the_future: { key: 'assets.errors.inTheFuture' },
  before_added: { key: 'assets.errors.beforeAdded' },
  holding_closed: { key: 'assets.errors.holdingClosed' },
}

export interface Problem {
  field?: FormField
  message: string
}

export function problemOf(error: unknown): Problem {
  const known = error instanceof ApiError ? REASONS[error.reason] : undefined
  if (!known) return { message: failureMessage(error) }
  return { field: known.field, message: i18n.global.t(known.key, LIMITS) }
}
