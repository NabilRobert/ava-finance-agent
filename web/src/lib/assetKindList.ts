// The asset kinds (D61) as one of the person's own lists (lib/ownLists.ts), so Account's
// "Jenis aset sendiri" and the kind pickers' "+ Jenis baru" are D60's category manager and
// quick add, given this adapter. Deleting a kind moves its holdings to an unpriced fixed kind
// of the same side, Lainnya picked first, or to another custom kind of that side. An owned
// kind asks whether it is liquid (D95), starting as its name says (D108); a debt never is, so
// an owed kind asks nothing.
import { isPricedKind, type HoldingSide } from './holdingKinds'
import type { Translate } from './holdingLines'
import {
  KIND_ICONS,
  addCustomKind,
  changeCustomKind,
  customKindLook,
  customKinds,
  customKindsFor,
  deleteCustomKind,
  fixedKindName,
  fixedKindsFor,
  startsLiquid,
  type CustomKind,
} from './customKinds'
import type { HoldingKind } from './holdingKinds'
import type { MoveChoices, OwnItem, OwnListAdapter, OwnSwitch } from './ownLists'

const CATCH_ALL: HoldingKind = 'other' // Lainnya: where a deleted kind's holdings go unless chosen otherwise
const asSide = (side: string): HoldingSide => (side === 'owed' ? 'owed' : 'owned')

function itemOf(kind: CustomKind): OwnItem {
  const { kind_id: id, name, side, colour, icon, is_liquid: isSwitchedOn } = kind
  return { id, name, side, colour, icon, isSwitchedOn }
}

function kindOf(item: OwnItem): CustomKind {
  const { id: kind_id, name, side, colour, icon, isSwitchedOn } = item
  return { kind_id, name, side: asSide(side), colour, icon, is_liquid: isSwitchedOn ?? false }
}

function liquidSwitch(side: string, t: Translate): OwnSwitch | null {
  if (asSide(side) !== 'owned') return null
  return { label: t('assets.liquid.switch'), note: t('assets.liquid.meaning'), startsOnFor: startsLiquid }
}

function moveChoices(item: OwnItem, t: Translate): MoveChoices {
  const side = asSide(item.side)
  const unpriced = fixedKindsFor(side).filter((kind) => !isPricedKind(kind))
  const fixed = [CATCH_ALL, ...unpriced.filter((kind) => kind !== CATCH_ALL)]
  const others = customKindsFor(customKinds.list, side).filter((kind) => kind.kind_id !== item.id)
  const choices = [
    ...fixed.map((kind) => ({ value: kind, label: fixedKindName(kind, customKinds.list, t) })),
    ...others.map((kind) => ({ value: kind.kind_id, label: kind.name })),
  ]
  return { choices, first: CATCH_ALL }
}

export function assetKindList(t: Translate): OwnListAdapter {
  return {
    messages: 'assetKinds',
    items: () => customKinds.list.map(itemOf),
    colours: () => customKinds.colours,
    icons: () =>
      customKinds.icons.filter((name) => KIND_ICONS[name]).map((name) => ({ name, icon: KIND_ICONS[name]! })),
    maxCustom: () => customKinds.maxCustom,
    sides: () => [
      { value: 'owned', label: t('assets.sides.owned') },
      { value: 'owed', label: t('assets.sides.owed') },
    ],
    sideLabel: () => t('assets.form.side'),
    lookOf: (item) => customKindLook(kindOf(item)),
    moveChoices: (item) => moveChoices(item, t),
    switchFor: (side) => liquidSwitch(side, t),
    pick: (item) => item.id,
    add: async ({ name, side, colour, icon, isSwitchedOn }) => {
      // No answer given: none is sent, and Yosan's default for the name decides (D108).
      const answer = isSwitchedOn === undefined ? {} : { is_liquid: isSwitchedOn }
      return itemOf(await addCustomKind({ name, side: asSide(side), colour, icon, ...answer }))
    },
    change: (id, { name, colour, icon, isSwitchedOn }) =>
      changeCustomKind(id, { name, colour, icon, is_liquid: isSwitchedOn }),
    remove: (id, moveTo) => deleteCustomKind(id, moveTo),
  }
}
