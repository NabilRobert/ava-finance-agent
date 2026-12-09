<script setup lang="ts">
// "What's new" for one release: a bottom sheet on a phone, a card in the middle of a
// desktop's screen (OverlayPanel's dialog; board WhatsNew). Reusable: it shows whichever
// release it's given, under Yosan's sparkle on the brand colour: each change on its own sunk
// card, an icon on the red tint, a title and a line, from lib/whatsNew.ts.
import { Sparkles } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { longDate } from '@/lib/dates'
import type { Release } from '@/lib/whatsNew'
import OverlayPanel from './OverlayPanel.vue'

const props = defineProps<{ release: Release }>()
const emit = defineEmits<{ close: [] }>()
const { t, locale } = useI18n()
const DATE_LENGTH = 10 // "2026-12-08": a second release that day adds "-2"
const shippedOn = computed(() => longDate(locale.value, new Date(`${props.release.id.slice(0, DATE_LENGTH)}T12:00:00`)))

function words(key: string, part: 'title' | 'note'): string {
  return t(`whatsNew.releases.${props.release.id}.${key}.${part}`)
}
</script>

<template>
  <OverlayPanel kind="dialog" :label="t('whatsNew.title')" @close="emit('close')">
    <div
      class="flex flex-col gap-5 px-6 pt-3 pb-[calc(2.125rem+env(safe-area-inset-bottom))] md:p-8"
      data-test="whats-new"
    >
      <span class="h-[5px] w-10 self-center rounded-sm bg-line md:hidden" aria-hidden="true" />
      <header class="flex items-center gap-3.5">
        <span class="grid size-12 shrink-0 place-items-center rounded-full bg-brand text-gold">
          <Sparkles class="size-[22px]" aria-hidden="true" />
        </span>
        <span class="flex flex-col gap-0.5">
          <h2 class="m-0 text-2xl">{{ t('whatsNew.title') }}</h2>
          <span class="text-[13px] text-muted">{{ shippedOn }}</span>
        </span>
      </header>
      <ul class="m-0 flex list-none flex-col gap-3 p-0">
        <li
          v-for="change in release.changes"
          :key="change.key"
          class="flex gap-3 rounded-[20px] bg-sunk p-3.5"
          data-test="whats-new-change"
        >
          <span class="grid size-9 shrink-0 place-items-center rounded-full bg-(--cat-red-tint) text-plum-ink">
            <component :is="change.icon" class="size-[18px]" aria-hidden="true" />
          </span>
          <span class="flex min-w-0 flex-col gap-[3px]">
            <span class="text-[15px] font-bold">{{ words(change.key, 'title') }}</span>
            <span class="text-sm leading-[1.45] text-muted">{{ words(change.key, 'note') }}</span>
          </span>
        </li>
      </ul>
      <button class="btn btn-primary w-full" data-test="whats-new-close" @click="emit('close')">
        {{ t('whatsNew.gotIt') }}
      </button>
    </div>
  </OverlayPanel>
</template>
