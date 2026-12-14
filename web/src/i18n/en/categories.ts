// English, a person's own categories (D60): the same keys as ../id/categories.ts.
import type categoriesId from '../id/categories'

const categories: typeof categoriesId = {
  categories: {
    title: 'Your categories',
    count: '{n} of {max}',
    none: 'Only the built-in ones so far. Add your own, like “Kopi” or “Jajan Anak”.',
    name: 'Name',
    namePlaceholder: 'e.g. kopi susu',
    colour: 'Colour',
    icon: 'Icon',
    colours: { gold: 'Gold', teal: 'Teal', red: 'Red', blue: 'Blue', pink: 'Pink', mint: 'Mint' },
    add: 'Add {name}',
    saveChange: 'Save',
    edit: 'Change {name}',
    delete: 'Delete {name}',
    moveTo: 'Move its entries to',
    confirmDelete: 'Delete',
    quickSave: 'Add',
    new: 'New category',
    problems: {
      name_taken: 'You already have a category with that name.',
      built_in_name: 'That name is one of Yosan’s own categories.',
      too_many_categories: 'You have the most categories there can be.',
      bad_name: 'Give it a name of up to 40 characters.',
      sensitive_number: 'That name looks like an account or card number. Use another, e.g. “Coffee”.',
    },
  },
}

export default categories
