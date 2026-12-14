// Arrow keys in a row of choices (role=radiogroup), as a radio group should behave: the
// choice moves to the next or previous option, wrapping round, and focus follows it.
// Shared by SegmentedControl and the Assets form's kind chips.
export function stepChoice<T>(options: readonly T[], current: T, offset: number, event: KeyboardEvent): T | null {
  const index = options.indexOf(current)
  const next = options[(index + offset + options.length) % options.length]
  if (next === undefined) return null
  const group = (event.currentTarget as HTMLElement).closest('[role=radiogroup]')
  group?.querySelectorAll<HTMLElement>('[role=radio]')[options.indexOf(next)]?.focus()
  return next
}
