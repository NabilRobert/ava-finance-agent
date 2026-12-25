// Whether the page is on a phone-width screen, for the few choices made in code rather than
// CSS: a sheet or a menu, a short or a long placeholder. isPhoneScreen reads it once, when
// needed; usePhoneScreen follows it, for a component that must change shape when a window
// is resized across the line. The width matches Tailwind's md breakpoint, where the layouts
// switch.
import { onBeforeUnmount, onMounted, readonly, ref, type Ref } from 'vue'

const PHONE = '(max-width: 767px)'

export function isPhoneScreen(): boolean {
  return window.matchMedia?.(PHONE).matches ?? false
}

export function usePhoneScreen(): Readonly<Ref<boolean>> {
  const isPhone = ref(isPhoneScreen())
  // Optional calls: the unit tests stand in a bare { matches } for matchMedia's answer.
  const query = window.matchMedia?.(PHONE)
  const follow = (event: MediaQueryListEvent): void => {
    isPhone.value = event.matches
  }
  onMounted(() => query?.addEventListener?.('change', follow))
  onBeforeUnmount(() => query?.removeEventListener?.('change', follow))
  return readonly(isPhone)
}
