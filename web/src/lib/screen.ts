// Whether the page is on a phone-width screen, for the few choices made in code rather than
// CSS: a sheet or a menu, a short or a long placeholder. Read when needed, not watched; the
// width matches Tailwind's md breakpoint, where the layouts switch.
const PHONE = '(max-width: 767px)'

export function isPhoneScreen(): boolean {
  return window.matchMedia?.(PHONE).matches ?? false
}
