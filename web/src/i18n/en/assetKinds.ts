// English, a person's own asset kinds (D61): the same keys as ../id/assetKinds.ts.
import type assetKindsId from '../id/assetKinds'

const assetKinds: typeof assetKindsId = {
  assetKinds: {
    title: 'Your asset kinds',
    none: 'Only the built-in kinds so far. Add your own, like “Stocks” or “Mutual Funds”.',
    namePlaceholder: 'e.g. stocks',
    moveTo: 'Move its holdings to',
    new: 'New kind',
    loadError: 'Your asset kinds couldn’t load.',
    loadErrorNote: 'Yosan can’t be reached right now. Your kinds and holdings are safe; try again in a moment.',
    problems: {
      gone: 'That kind was already deleted, maybe on another device.',
      bad_name: 'Type a name for the kind first, such as “Stocks”.',
      name_taken: 'You already have a kind with that name.',
      name_is_fixed: 'That name is one of Yosan’s own kinds.',
      sensitive_number: 'That name looks like an account or card number. Use another, e.g. “Stocks”.',
      unknown_colour: 'That colour isn’t one of Yosan’s.',
      unknown_icon: 'That icon isn’t one of Yosan’s.',
      too_many: 'You have the most kinds there can be.',
      move_to_not_fitting: 'Its holdings can’t move there. Pick another kind on the same side.',
      kind_not_for_side: 'That kind is for the other side. Pick one for this side.',
      unknown_kind: 'That kind is gone. Pick another.',
    },
  },
}

export default assetKinds
