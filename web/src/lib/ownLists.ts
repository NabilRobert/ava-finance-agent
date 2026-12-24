// A person's own list beside a fixed one: their categories (D60) and their asset kinds (D61).
// Account's manager, its editor and the pickers' "+ New" (components/categories/*) work on
// any such list through an adapter: where its items, colours and icons come from, how one
// is added, changed or deleted, what a deleted one's things may move to, and which of the
// list's own messages to use. The categories' adapter is here, so the entries' pages keep
// passing only a business id; the asset kinds' is in lib/assetKindList.ts.
import type { Component } from 'vue'
import { ApiError } from './api'
import { CUSTOM_ICONS, categoriesFor, lookOf } from './categories'
import { addCustomCategory, changeCustomCategory, customCategories, deleteCustomCategory } from './customCategories'
import { failureMessage } from './failure'
import type { Translate } from './holdingLines'
import type { Option } from './options'
import type { Entry } from './types'

// One of the person's own, whatever the list: its side is a category's direction or a
// kind's side (owned, owed).
export interface OwnItem {
  id: string
  name: string
  side: string
  colour: string
  icon: string
  isSwitchedOn?: boolean // the list's own yes/no (OwnSwitch); absent for a list with none
}
export type OwnFields = Omit<OwnItem, 'id'>
export type OwnChanges = Partial<Pick<OwnItem, 'name' | 'colour' | 'icon' | 'isSwitchedOn'>>

// A yes/no a list may ask beside the look, such as whether an asset kind is liquid (D95).
// The categories ask none.
export interface OwnSwitch {
  label: string
  note: string // one line under the label, saying what it means
  // How a new item of this name starts, until the person flips it; absent: off (D95, D108).
  startsOnFor?: (name: string) => boolean
}

export interface OwnLook {
  tint: string
  ink: string
  icon: Component
}

export interface MoveChoices {
  choices: Option<string>[]
  first: string // picked when the delete form opens: the catch-all
}

export interface OwnListAdapter {
  // Where the list's own words are: <messages>.title, none, namePlaceholder, moveTo, new
  // and problems.<reason>, one for each of OWN_LIST_PROBLEMS, and problems.gone for one
  // deleted elsewhere. The words both lists share
  // stay under categories.*.
  messages: string
  items: () => OwnItem[]
  colours: () => string[]
  icons: () => { name: string; icon: Component }[]
  maxCustom: () => number
  sides: () => Option<string>[]
  sideLabel: () => string
  lookOf: (item: OwnItem) => OwnLook
  moveChoices: (item: OwnItem) => MoveChoices
  // The yes/no one side's items take, or null for a side that asks none; absent: no side does.
  switchFor?: (side: string) => OwnSwitch | null
  pick: (item: OwnItem) => string // what a picker takes once one is made: a name or an id
  add: (fields: OwnFields) => Promise<OwnItem>
  change: (id: string, changes: OwnChanges) => Promise<void>
  remove: (id: string, moveTo: string) => Promise<number>
}

// What Yosan answers, as {"detail": reason}, when it won't keep a change to either list
// (src/ava/api/problems.py): the same reasons for categories and asset kinds.
export const OWN_LIST_PROBLEMS: readonly string[] = [
  'bad_name',
  'name_taken',
  'name_is_fixed',
  'sensitive_number',
  'unknown_colour',
  'unknown_icon',
  'too_many',
  'move_to_not_fitting',
]

// Yosan's 404 for one that isn't the person's (any more): its reason is an English sentence
// ("no such asset kind of this person's"), so the status says it, not the reason.
const NOT_FOUND = 404

// A refusal in the list's own words when it is one of the known ones, else the usual message.
export function refusalWords(error: unknown, list: OwnListAdapter, t: Translate): string {
  if (error instanceof ApiError && error.status === NOT_FOUND) return t(`${list.messages}.problems.gone`)
  const reason = error instanceof ApiError ? error.reason : ''
  return OWN_LIST_PROBLEMS.includes(reason) ? t(`${list.messages}.problems.${reason}`) : failureMessage(error)
}

const asDirection = (side: string): Entry['direction'] => (side === 'income' ? 'income' : 'spending')

function categoryItems(): OwnItem[] {
  return customCategories.list.map((category) => ({
    id: category.category_id,
    name: category.name,
    side: category.direction,
    colour: category.colour,
    icon: category.icon,
  }))
}

// The entries' categories (D60), for the person or the business they switched to.
export function categoryList(businessId: string | null, t: Translate): OwnListAdapter {
  return {
    messages: 'categories',
    items: categoryItems,
    colours: () => customCategories.colours,
    icons: () =>
      customCategories.icons.filter((name) => CUSTOM_ICONS[name]).map((name) => ({ name, icon: CUSTOM_ICONS[name]! })),
    maxCustom: () => customCategories.maxCustom,
    sides: () => [
      { value: 'spending', label: t('common.spending') },
      { value: 'income', label: t('common.income') },
    ],
    sideLabel: () => t('entries.direction'),
    lookOf: (item) => lookOf(item.name),
    moveChoices: (item) => {
      const names = categoriesFor(asDirection(item.side)).filter((name) => name !== item.name)
      // The catch-all (Lainnya, Pemasukan Lain) is last in the list and picked first.
      return { choices: names.map((name) => ({ value: name, label: name })), first: names.at(-1) ?? '' }
    },
    pick: (item) => item.name,
    add: async ({ name, side, colour, icon }) => {
      const added = await addCustomCategory(businessId, { name, direction: asDirection(side), colour, icon })
      return { id: added.category_id, name: added.name, side: added.direction, colour: added.colour, icon: added.icon }
    },
    change: (id, changes) => changeCustomCategory(businessId, id, changes),
    remove: (id, moveTo) => deleteCustomCategory(businessId, id, moveTo),
  }
}
