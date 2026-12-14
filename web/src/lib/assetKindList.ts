// The asset kinds (D61) as one of the person's own lists (lib/ownLists.ts), so Account's
// "Jenis aset sendiri" and the kind pickers' "+ Jenis baru" are D60's category manager and
// quick add, given this adapter. Deleting a kind moves its holdings to an unpriced fixed kind
// of the same side, Lainnya picked first, or to another custom kind of that side.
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
  fixedKindsFor,
  type CustomKind,
} from './customKinds'
import type { MoveChoices, OwnItem, OwnListAdapter } from './ownLists'

const CATCH_ALL = 'other' // Lainnya: where a deleted kind's holdings go unless chosen otherwise
const asSide = (side: string): HoldingSide => (side === 'owed' ? 'owed' : 'owned')

function itemOf(kind: CustomKind): OwnItem {
  return { id: kind.kind_id, name: kind.name, side: kind.side, colour: kind.colour, icon: kind.icon }
}

function kindOf(item: OwnItem): CustomKind {
  return { kind_id: item.id, name: item.name, side: asSide(item.side), colour: item.colour, icon: item.icon }
}

function moveChoices(item: OwnItem, t: Translate): MoveChoices {
  const side = asSide(item.side)
  const unpriced = fixedKindsFor(side).filter((kind) => !isPricedKind(kind))
  const fixed = [CATCH_ALL, ...unpriced.filter((kind) => kind !== CATCH_ALL)]
  const others = customKindsFor(customKinds.list, side).filter((kind) => kind.kind_id !== item.id)
  const choices = [
    ...fixed.map((kind) => ({ value: kind, label: t(`assets.kinds.${kind}`) })),
    ...others.map((kind) => ({ value: kind.kind_id, label: kind.name })),
  ]
  return { choices, first: CATCH_ALL }
}

export function assetKindList(t: Translate): OwnListAdapter {
  return {
    messages: 'assetKinds',
    problems: [
      'bad_name',
      'name_taken',
      'name_is_fixed',
      'sensitive_number',
      'unknown_colour',
      'unknown_icon',
      'too_many_kinds',
      'move_to_not_fitting',
    ],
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
    pick: (item) => item.id,
    add: async ({ name, side, colour, icon }) =>
      itemOf(await addCustomKind({ name, side: asSide(side), colour, icon })),
    change: (id, changes) => changeCustomKind(id, changes),
    remove: (id, moveTo) => deleteCustomKind(id, moveTo),
  }
}
