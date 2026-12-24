// People's own asset kinds (D61): Saham, Kripto, Deposito beside the fixed kinds (AS2). Each
// is for owned or owed, with a colour and an icon from the sets Yosan lists, and a holding of
// one is stored as kind `other` linked to it, valued by hand like property. Loaded when the
// Assets page or Account's assets section opens; the Add sheet's and the drawer's pickers,
// the rows and the breakdown read them. A picker's choice is one string: a fixed kind's value
// or a custom kind's id (uuids never look like a kind's value), as Yosan's move_to is.
import type { Component } from 'vue'
import { reactive } from 'vue'
import {
  Bitcoin,
  Briefcase,
  Building,
  Car,
  ChartPie,
  CreditCard,
  Gem,
  GraduationCap,
  HandCoins,
  Heart,
  House,
  Landmark,
  PiggyBank,
  Tag,
  TrendingUp,
  Wallet,
} from 'lucide-vue-next'
import { deleteJson, getJson, patchJson, postJson, putJson } from './api'
import { familyLook } from './categories'
import { HOLDING_KINDS, kindLook, type HoldingKind, type HoldingSide, type KindLook } from './holdingKinds'
import { forgetOnSignOut } from './session'
import type { Translate } from './holdingLines'

export interface CustomKind {
  kind_id: string
  name: string
  side: HoldingSide
  colour: string
  icon: string
  is_liquid: boolean // counted as liquid on the Assets page (D95); always false for owed
}
// is_liquid left out: Yosan's default for the name decides (D108).
export type NewKind = Omit<CustomKind, 'kind_id' | 'is_liquid'> & { is_liquid?: boolean }
export type KindChanges = Partial<Pick<CustomKind, 'name' | 'colour' | 'icon' | 'is_liquid'>>

interface KindList {
  fixed?: Partial<Record<HoldingSide, string[]>>
  custom?: CustomKind[]
  colours?: string[]
  icons?: string[]
  liquid_names?: string[]
  max_custom?: number
  fixed_liquid?: Partial<Record<string, boolean>>
}

// The icons a custom kind may take, by the lucide names Yosan lists (KIND_ICONS in Python).
export const KIND_ICONS: Record<string, Component> = {
  tag: Tag,
  'trending-up': TrendingUp,
  bitcoin: Bitcoin,
  landmark: Landmark,
  'piggy-bank': PiggyBank,
  briefcase: Briefcase,
  building: Building,
  wallet: Wallet,
  'chart-pie': ChartPie,
  gem: Gem,
  car: Car,
  house: House,
  'credit-card': CreditCard,
  'hand-coins': HandCoins,
  'graduation-cap': GraduationCap,
  heart: Heart,
}

export const customKinds = reactive({
  list: [] as CustomKind[],
  fixed: { owned: [], owed: [] } as Record<HoldingSide, HoldingKind[]>, // empty until loaded
  colours: [] as string[],
  icons: [] as string[],
  // A new kind with one of these names starts liquid (D108), as Yosan tidies and case-folds them.
  liquidNames: [] as string[],
  maxCustom: 0,
  // Each owned fixed kind: liquid for this person (D103), their answer or Yosan's default.
  fixedLiquid: {} as Partial<Record<HoldingKind, boolean>>,
  hasFailed: false, // the last load failed: Account offers a retry, not a list of none
})

const BASE = '/api/assets/kinds'
const isHoldingKind = (value: string): value is HoldingKind => (HOLDING_KINDS as readonly string[]).includes(value)

function fixedKindsOf(answer: KindList): Record<HoldingSide, HoldingKind[]> {
  return {
    owned: (answer.fixed?.owned ?? []).filter(isHoldingKind),
    owed: (answer.fixed?.owed ?? []).filter(isHoldingKind),
  }
}

export async function loadCustomKinds(): Promise<void> {
  const answer = await getJson<KindList>(BASE)
  // Anything missing reads as none: the fixed kinds keep working whatever comes back.
  Object.assign(customKinds, {
    list: answer.custom ?? [],
    fixed: fixedKindsOf(answer),
    colours: answer.colours ?? [],
    icons: answer.icons ?? [],
    liquidNames: answer.liquid_names ?? [],
    maxCustom: answer.max_custom ?? 0,
    fixedLiquid: answer.fixed_liquid ?? {},
  })
}

// For the pages, and after a change that worked: a load that fails keeps what was there, so
// the pickers still offer the fixed kinds and the person can add a holding; the next page
// visit tries again. A change is never reported as failed only because this reload failed:
// it was kept, and trying it again would be refused (name_taken, or a 404).
export async function refreshCustomKinds(): Promise<void> {
  try {
    await loadCustomKinds()
    customKinds.hasFailed = false
  } catch {
    customKinds.hasFailed = true // the fixed kinds are enough to go on with
  }
}

// A write, then the list as Yosan now has it, whether the write worked or not: one deleted
// elsewhere (a 404) leaves the list instead of staying there to be tried again.
async function thenRefresh<T>(write: Promise<T>): Promise<T> {
  try {
    return await write
  } finally {
    await refreshCustomKinds()
  }
}

// What nobody sees (a zero-width space from a paste) and control marks, which Yosan's tidy_name
// drops (src/ava/lists/category_names.py). It keeps a joiner between two emoji, which no liquid
// name holds, so dropping every one here reads the same.
const UNSEEN = /[\p{Cf}\p{Cc}\p{Cs}]/gu

// Whether a new kind of this name starts liquid (D108), read the way Yosan's tidy_name reads it:
// full-width forms made plain (NFKC), unseen marks dropped, spaces collapsed, case ignored, the
// whole name. Only shown: an untouched switch sends no answer, so Yosan decides, and a list that
// failed to load shows it off.
export function startsLiquid(name: string): boolean {
  const seen = name.normalize('NFKC').replace(UNSEEN, (mark) => (/\s/.test(mark) ? mark : ''))
  const tidied = seen.split(/\s+/).filter(Boolean).join(' ').toLowerCase()
  return customKinds.liquidNames.includes(tidied)
}

export async function addCustomKind(fields: NewKind): Promise<CustomKind> {
  return (await thenRefresh(postJson<{ kind: CustomKind }>(BASE, fields))).kind
}

export async function changeCustomKind(kindId: string, changes: KindChanges): Promise<void> {
  await thenRefresh(patchJson(`${BASE}/${kindId}`, changes))
}

// Whether an owned fixed kind counts as liquid for the person (D103); its holdings follow,
// except one given its own answer in the drawer.
export async function chooseFixedKindLiquidity(kind: HoldingKind, isLiquid: boolean): Promise<void> {
  await thenRefresh(putJson(`${BASE}/fixed/${kind}`, { is_liquid: isLiquid }))
}

// Deletes one, moving its holdings to `moveTo` (a fixed kind or another custom kind's id).
export async function deleteCustomKind(kindId: string, moveTo: string): Promise<number> {
  const answer = await thenRefresh(deleteJson<{ moved: number }>(`${BASE}/${kindId}`, { move_to: moveTo }))
  return answer.moved
}

// The fixed kinds a side may take, in the Add form's order; all of them until Yosan's list
// has loaded, as before custom kinds.
export function fixedKindsFor(side: HoldingSide): HoldingKind[] {
  const listed = customKinds.fixed[side]
  return listed.length ? HOLDING_KINDS.filter((kind) => listed.includes(kind)) : [...HOLDING_KINDS]
}

export function customKindsFor(kinds: readonly CustomKind[], side: HoldingSide): CustomKind[] {
  return kinds.filter((kind) => kind.side === side)
}

export function customKindLook(kind: CustomKind): KindLook {
  return { ...familyLook(kind.colour), icon: KIND_ICONS[kind.icon] ?? Tag }
}

// What a holding or a line is: its custom kind when it has one, else its fixed kind.
export interface KindOf {
  kind: HoldingKind
  custom_kind_id?: string | null
}

export function customKindOf(holding: KindOf, kinds: readonly CustomKind[]): CustomKind | undefined {
  return holding.custom_kind_id ? kinds.find((kind) => kind.kind_id === holding.custom_kind_id) : undefined
}

// Yosan's name for a fixed kind, marked as Yosan's ("Obligasi (Yosan)") when one of the
// person's own kinds has the same name, so two never read alike. That happens only with an
// own kind made before the fixed one existed, as "Obligasi" before D103: names are checked
// only when a kind is made or renamed.
export function fixedKindName(kind: HoldingKind, custom: readonly CustomKind[], t: Translate): string {
  const name = t(`assets.kinds.${kind}`)
  const folded = name.toLocaleLowerCase()
  const isTwin = custom.some((own) => own.name.trim().toLocaleLowerCase() === folded)
  return isTwin ? t('assets.kindTwin', { name }) : name
}

// A custom kind that is gone (deleted elsewhere) reads as its fixed kind, `other`.
export function kindName(holding: KindOf, kinds: readonly CustomKind[], t: Translate): string {
  return customKindOf(holding, kinds)?.name ?? fixedKindName(holding.kind, kinds, t)
}

export function lookOfHolding(holding: KindOf, kinds: readonly CustomKind[]): KindLook {
  const custom = customKindOf(holding, kinds)
  return custom ? customKindLook(custom) : kindLook(holding.kind)
}

export interface KindOption {
  value: string // a fixed kind's value or a custom kind's id
  label: string
  look: KindLook
}

// A picker's options: the fixed kinds given, then the custom ones.
export function kindOptions(fixed: readonly HoldingKind[], custom: readonly CustomKind[], t: Translate): KindOption[] {
  const fixedOptions = fixed.map((kind) => ({
    value: kind,
    label: fixedKindName(kind, custom, t),
    look: kindLook(kind),
  }))
  const customOptions = custom.map((kind) => ({ value: kind.kind_id, label: kind.name, look: customKindLook(kind) }))
  return [...fixedOptions, ...customOptions]
}

export function choiceOf(holding: KindOf): string {
  return holding.custom_kind_id || holding.kind
}

export function isFixedChoice(choice: string): choice is HoldingKind {
  return isHoldingKind(choice)
}

// The last person's own asset kinds never show for the next one.
forgetOnSignOut(() => {
  Object.assign(customKinds, {
    list: [],
    fixed: { owned: [], owed: [] },
    colours: [],
    icons: [],
    maxCustom: 0,
    hasFailed: false,
  })
})
