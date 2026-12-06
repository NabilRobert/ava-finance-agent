<script setup lang="ts">
// A panel over the page, on a scrim: the design's drawer (from the right on a desktop,
// the whole screen on a phone) or its bottom sheet. Escape or the scrim closes it, focus
// moves into it on opening and back to where it was on closing, and the page behind
// stops scrolling meanwhile.
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

const props = withDefaults(
  defineProps<{
    label: string
    kind?: 'drawer' | 'sheet'
    width?: string // the drawer's width on a desktop, a Tailwind class
    tone?: string // the phone's page colour behind the content
  }>(),
  { kind: 'drawer', width: 'md:w-[460px]', tone: 'bg-card' },
)
const emit = defineEmits<{ close: [] }>()
const panel = ref<HTMLElement | null>(null)
let returnFocusTo: HTMLElement | null = null
let pageOverflow = ''

function closeOnEscape(event: KeyboardEvent): void {
  if (event.key === 'Escape') emit('close')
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
  document.body.style.overflow = pageOverflow
  document.removeEventListener('keydown', closeOnEscape)
  returnFocusTo?.focus?.()
})

const PLACES = {
  drawer: 'inset-0 md:left-auto animate-sheet md:animate-drawer md:border-l md:border-line',
  sheet: 'inset-x-0 bottom-0 max-h-[90dvh] rounded-t-xs animate-sheet',
}
</script>

<template>
  <Teleport to="body">
    <div
      class="fixed inset-0 z-40 animate-scrim"
      :class="props.kind === 'sheet' ? 'bg-[rgb(6_24_32/0.5)]' : 'bg-[rgb(6_24_32/0.38)]'"
      aria-hidden="true"
      data-test="scrim"
      @click="emit('close')"
    />
    <section
      ref="panel"
      class="fixed z-50 flex flex-col overflow-y-auto text-ink shadow-[-20px_0_50px_rgb(6_24_32/0.18)] outline-none md:bg-card"
      :class="[PLACES[props.kind], props.width, props.tone]"
      role="dialog"
      aria-modal="true"
      :aria-label="label"
      tabindex="-1"
    >
      <slot />
    </section>
  </Teleport>
</template>
