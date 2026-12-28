<script setup lang="ts">
// The bell's button (D142): round, with the unread count on a badge ("9+" past nine). Its
// label says the count to a screen reader. The badge is the side menu's count badge. With no count (none unread, or the bell couldn't
// load) it's the bare bell. The header's on the card colour; Home's hero on the brand colour.
import { Bell } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { countLabel } from '@/lib/bell'

const props = defineProps<{ count: number | null; isOpen: boolean; onBrand?: boolean }>()
const emit = defineEmits<{ open: [] }>()
const { t } = useI18n()
const hasUnread = computed(() => props.count !== null && props.count > 0)
const label = computed(() => (hasUnread.value ? t('bell.labelUnread', { count: props.count }) : t('bell.label')))
</script>

<template>
  <button
    type="button"
    class="relative grid size-11 shrink-0 place-items-center rounded-full"
    :class="onBrand ? 'bg-on-brand/12 text-on-brand' : 'bg-card text-ink shadow-[0_2px_8px_rgb(0_0_0/0.08)]'"
    :aria-label="label"
    :title="label"
    aria-haspopup="dialog"
    :aria-expanded="isOpen"
    data-test="bell"
    @click="emit('open')"
  >
    <Bell class="size-5" aria-hidden="true" />
    <span
      v-if="hasUnread && count !== null"
      class="absolute -top-0.5 -right-0.5 grid h-5 min-w-5 place-items-center rounded-full bg-neg px-1 text-[11px] leading-none font-bold text-card ring-2 ring-card"
      aria-hidden="true"
      data-test="bell-count"
    >
      {{ countLabel(count) }}
    </span>
  </button>
</template>
