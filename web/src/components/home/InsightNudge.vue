<script setup lang="ts">
// "Yosan punya wawasan baru · Lihat" (board Main): a dark band leading to Wawasan. On a phone
// Wawasan sits under More, so Home always shows this band as the way in: with news when the
// month has enough to compare with last month (hasNews), else a plain invitation. The ink
// colour is the band, the page colour its text, so it stands out in light and in dark.
import { Sparkles } from 'lucide-vue-next'

defineProps<{ hasNews: boolean }>()
</script>

<template>
  <RouterLink
    to="/insights"
    class="flex items-center gap-3 rounded-[18px] bg-ink py-3 pr-3 pl-4 text-page no-underline"
    data-test="insight-nudge"
  >
    <Sparkles class="size-5 shrink-0 text-gold" aria-hidden="true" />
    <span class="flex-1 text-sm font-semibold">{{ $t(hasNews ? 'home.nudge' : 'home.nudgeQuiet') }}</span>
    <span class="rounded-xl bg-gold px-3.5 py-[7px] text-[13px] font-bold text-on-gold">{{
      $t('home.business.look')
    }}</span>
  </RouterLink>
</template>
