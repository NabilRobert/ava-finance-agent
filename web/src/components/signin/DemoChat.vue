<script setup lang="ts">
// The sign-in panel's demo, looping like the design's: notes and questions one after
// another every 1.1s, Ava typing before each reply, the newest twelve kept under a
// fading top edge. Decoration only, so screen readers skip it.
import { Check } from 'lucide-vue-next'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

const STEP_MS = 1100
const KEPT = 12

type Line = { who: 'you'; text: string } | { who: 'typing' } | { who: 'ava'; text: string; isSaved?: boolean }

const { t } = useI18n()
const step = ref(1)
let timer: ReturnType<typeof setInterval> | undefined

// Every line comes from the interface language's messages: in Indonesian and English the
// person writes in Indonesian, in rupiah; in Japanese they write in Japanese, in yen (D41).
const script = computed<Line[]>(() => [
  { who: 'you', text: t('signin.demo.noteCoffee') },
  { who: 'typing' },
  { who: 'ava', text: t('signin.demo.savedCoffee'), isSaved: true },
  { who: 'you', text: t('signin.demo.askCoffeeQuestion') },
  { who: 'typing' },
  { who: 'ava', text: t('signin.demo.askCoffee') },
  { who: 'you', text: t('signin.demo.noteRide') },
  { who: 'typing' },
  { who: 'ava', text: t('signin.demo.savedRide'), isSaved: true },
  { who: 'you', text: t('signin.demo.askLeftQuestion') },
  { who: 'typing' },
  { who: 'ava', text: t('signin.demo.askLeft') },
  { who: 'you', text: t('signin.demo.noteBill') },
  { who: 'typing' },
  { who: 'ava', text: `${t('signin.demo.savedBill')} · ${t('signin.demo.receiptKept')}`, isSaved: true },
])
// A typing bubble only shows while it's the newest line; then the reply replaces it.
const shown = computed(() => {
  const lines: { key: number; line: Line }[] = []
  for (let index = Math.max(0, step.value - KEPT); index < step.value; index++) {
    const line = script.value[index % script.value.length] as Line
    if (line.who === 'typing' && index < step.value - 1) continue
    lines.push({ key: index, line })
  }
  return lines
})

onMounted(() => (timer = setInterval(() => step.value++, STEP_MS)))
onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <div
    class="flex h-full flex-col justify-end gap-2.5 overflow-hidden [mask-image:linear-gradient(to_bottom,transparent_0,#000_70px)]"
    aria-hidden="true"
  >
    <template v-for="{ key, line } in shown" :key="key">
      <span
        v-if="line.who === 'you'"
        class="max-w-[85%] shrink-0 self-end rounded-[18px_18px_6px_18px] bg-white/14 px-3.5 py-2 text-[15px] leading-snug motion-safe:animate-[drop-in_380ms_var(--ease-drop)_both] md:text-[17px]"
      >
        {{ line.text }}
      </span>
      <span
        v-else-if="line.who === 'typing'"
        class="flex shrink-0 gap-[5px] self-start rounded-[6px_18px_18px_18px] bg-white px-3.5 py-3 motion-safe:animate-[drop-in_380ms_var(--ease-drop)_both]"
      >
        <span
          v-for="dot in 3"
          :key="dot"
          class="size-1.5 rounded-full bg-plum motion-safe:animate-[pulse-dot_1s_infinite]"
          :style="{ animationDelay: `${(dot - 1) * 0.2}s` }"
        />
      </span>
      <span
        v-else
        class="flex max-w-[85%] shrink-0 items-center gap-2 self-start rounded-[6px_18px_18px_18px] bg-white px-3.5 py-2 text-[15px] leading-snug text-[#0d2b38] motion-safe:animate-[drop-in_380ms_var(--ease-drop)_both] md:text-[17px]"
      >
        <template v-if="line.isSaved"
          ><Check class="size-[15px] shrink-0 text-[#2b7472]" :stroke-width="2.4" />{{ t('signin.demo.saved') }}
          <b>{{ line.text }}</b></template
        >
        <template v-else>{{ line.text }}</template>
      </span>
    </template>
  </div>
</template>
