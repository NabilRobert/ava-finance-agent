<script setup lang="ts">
// Where a request came from, as a small pill on Proses Yosan and the Logs page: its row,
// the opened story's header and the phone's opened card. Each channel takes a category
// colour family from the theme tokens, so it follows every theme. A request recorded before
// the channel was stored (null) reads "unknown" on a dashed edge rather than showing
// nothing, so a missing tag never looks like a page that forgot to draw one.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Channel } from '@/lib/activity'

const props = defineProps<{ channel: Channel | null }>()
const { t } = useI18n()

const CHANNEL_TONES: Record<Channel, string> = {
  telegram: 'bg-(--cat-blue-tint) text-(--cat-blue-ink)',
  whatsapp: 'bg-(--cat-mint-tint) text-(--cat-mint-ink)',
  web: 'bg-(--cat-gold-tint) text-(--cat-gold-ink)',
}
const UNKNOWN_TONE = 'border border-dashed border-line text-muted'

const tone = computed(() => (props.channel ? CHANNEL_TONES[props.channel] : UNKNOWN_TONE))
const label = computed(() => (props.channel ? t(`activity.channels.${props.channel}`) : t('activity.channelUnknown')))
</script>

<template>
  <span
    class="inline-flex items-center rounded-[10px] px-2 py-px text-xs font-bold whitespace-nowrap"
    :class="tone"
    :data-test="`channel-tag-${channel ?? 'unknown'}`"
    >{{ label }}</span
  >
</template>
