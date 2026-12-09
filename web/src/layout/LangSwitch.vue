<script setup lang="ts">
// ID / EN / JA: the interface language, remembered in this browser. A small segmented
// control on the sunk track, as in the sidebar's foot.
import { useI18n } from 'vue-i18n'
import { switchLang } from '@/i18n'
import { LANGS } from '@/lib/preferences'

const { locale } = useI18n()
</script>

<template>
  <span class="flex shrink-0 gap-0.5 rounded-[12px] bg-sunk p-[3px]" title="Bahasa / Language / 言語">
    <button
      v-for="lang in LANGS"
      :key="lang"
      class="flex h-7 items-center justify-center rounded-[9px] px-[9px] text-xs uppercase transition-colors duration-(--dur-ui)"
      :class="locale === lang ? 'bg-brand font-bold text-on-brand' : 'font-semibold text-ink hover:bg-card'"
      :aria-pressed="locale === lang"
      @click="switchLang(lang)"
    >
      {{ lang }}
    </button>
  </span>
</template>
