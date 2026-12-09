<script lang="ts">
// The open panels, oldest first, shared by every OverlayPanel on the page.
const openPanels: symbol[] = []
</script>

<script setup lang="ts">
// A panel over the page, on the theme's scrim (boards EntryDrawer, DesktopEntries, RangePicker,
// ScopeSwitch, ReceiptViewer): the drawer (a 440px panel from the right on a desktop, a sheet
// with a 28px top radius on a phone, starting `top` from the top), a bottom sheet, or a dialog
// (a bottom sheet on a phone, a card in the middle of a desktop's screen). Escape or the scrim closes it, focus
// moves into it on opening and back to where it was on closing, and the page behind
// stops scrolling meanwhile. A panel can open over another (the category picker over the
// edit drawer); Escape then closes only the top one.
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

const props = withDefaults(
  defineProps<{
    label: string
    kind?: 'drawer' | 'sheet' | 'dialog'
    width?: string // the drawer's width on a desktop, a Tailwind class
    tone?: string // the phone's page colour behind the content
    top?: string // where the phone's drawer sheet starts, a Tailwind class
  }>(),
  { kind: 'drawer', width: 'md:w-[440px]', tone: 'bg-card', top: 'top-[94px]' },
)
const emit = defineEmits<{ close: [] }>()
const panel = ref<HTMLElement | null>(null)
// Registered at setup, not on mount: a parent sets up before its children but mounts after
// them, and the order here must be the nesting order.
const self = Symbol('panel')
openPanels.push(self)
let returnFocusTo: HTMLElement | null = null
let pageOverflow = ''

function closeOnEscape(event: KeyboardEvent): void {
  if (event.key === 'Escape' && openPanels.at(-1) === self) emit('close')
}

onMounted(async () => {
  returnFocusTo = document.activeElement as HTMLElement | null
  pageOverflow = document.body.style.overflow
  document.body.style.overflow = 'hidden'
  document.addEventListener('keydown', closeOnEscape)
  await nextTick()
  panel.value?.focus()
})

onBeforeUnmount(() => {
  openPanels.splice(openPanels.indexOf(self), 1)
  document.body.style.overflow = pageOverflow
  document.removeEventListener('keydown', closeOnEscape)
  returnFocusTo?.focus?.()
})

const PLACES = {
  drawer:
    'inset-x-0 bottom-0 rounded-t-[28px] animate-sheet md:inset-y-0 md:right-0 md:left-auto md:top-0! md:rounded-none md:animate-drawer md:border-l md:border-line',
  sheet: 'inset-x-0 bottom-0 max-h-[90dvh] rounded-t-[28px] animate-sheet',
  // Centred with margins, not a transform: the opening animation moves it with a transform.
  dialog:
    'inset-x-0 bottom-0 max-h-[90dvh] rounded-t-[28px] animate-sheet md:inset-0 md:m-auto md:h-fit md:max-h-[80dvh] md:w-full md:max-w-[520px] md:rounded-3xl md:animate-drop',
}
</script>

<template>
  <!-- Scrim and panel share a layer, so a panel opened over another (in a later Teleport)
       dims the first, scrim and all. -->
  <Teleport to="body">
    <div
      class="fixed inset-0 z-50 animate-scrim bg-scrim"
      aria-hidden="true"
      data-test="scrim"
      @click="emit('close')"
    />
    <section
      ref="panel"
      class="fixed z-50 flex flex-col overflow-y-auto text-ink shadow-(--shadow-pop) outline-none md:bg-card"
      :class="[PLACES[props.kind], props.width, props.tone, props.kind === 'drawer' ? props.top : '']"
      role="dialog"
      aria-modal="true"
      :aria-label="label"
      tabindex="-1"
    >
      <slot />
    </section>
  </Teleport>
</template>
