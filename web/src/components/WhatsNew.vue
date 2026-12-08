<script setup lang="ts">
// "What's new" for one release: a bottom sheet on a phone, a card in the middle of a
// desktop's screen (OverlayPanel's dialog). Reusable: it shows whichever release it's
// given, its changes as an icon, a title and a line each, from lib/whatsNew.ts.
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
    <div class="flex flex-col gap-5 p-6 pb-[calc(1.5rem+env(safe-area-inset-bottom))] md:p-8" data-test="whats-new">
      <header class="flex items-start gap-3">
        <span class="grid size-10 shrink-0 place-items-center rounded-full bg-sunk text-brand-ink">
          <Sparkles class="size-5" aria-hidden="true" />
        </span>
        <span class="flex flex-col gap-0.5">
          <span class="text-2xl font-semibold">{{ t('whatsNew.title') }}</span>
          <span class="text-sm text-muted">{{ shippedOn }}</span>
        </span>
      </header>
      <ul class="m-0 flex list-none flex-col gap-4 p-0">
        <li v-for="change in release.changes" :key="change.key" class="flex gap-3" data-test="whats-new-change">
          <component :is="change.icon" class="mt-0.5 size-5 shrink-0 text-plum-ink" aria-hidden="true" />
          <span class="flex min-w-0 flex-col gap-0.5">
            <span class="font-semibold">{{ words(change.key, 'title') }}</span>
            <span class="text-[15px] leading-snug text-muted">{{ words(change.key, 'note') }}</span>
          </span>
        </li>
      </ul>
      <button class="btn btn-primary h-12 w-full md:h-11" data-test="whats-new-close" @click="emit('close')">
        {{ t('whatsNew.gotIt') }}
      </button>
    </div>
  </OverlayPanel>
</template>
