// Catatan's search: which loaded entries match what was typed. Every word has to appear in
// the entry's name or its category, in any case and any order, so "kopi makan" finds a
// "kopi susu" filed under Makan. Like the column filters, it searches the rows loaded for
// the span (the newest 200 at most).
import { categoryOfEntry } from '@/lib/columnFilters'
import type { Entry } from '@/lib/types'

function wordsOf(text: string): string[] {
  return text.toLocaleLowerCase().split(/\s+/).filter(Boolean)
}

export function isSearching(typed: string): boolean {
  return wordsOf(typed).length > 0
}

export function matchesSearch(entry: Entry, typed: string): boolean {
  const searched = `${entry.transaction_name} ${categoryOfEntry(entry)}`.toLocaleLowerCase()
  return wordsOf(typed).every((word) => searched.includes(word))
}
