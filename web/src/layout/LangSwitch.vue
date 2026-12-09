<script setup lang="ts">
// ID / EN / JA: the interface language, remembered in this browser.
import { useI18n } from 'vue-i18n'
import { switchLang } from '@/i18n'
import { LANGS } from '@/lib/preferences'

const { locale } = useI18n()
</script>

<template>
  <span class="flex shrink-0 gap-0.5 rounded-xs border border-line bg-card p-0.5" title="Bahasa / Language / 言語">
    <button
      v-for="lang in LANGS"
      :key="lang"
      class="flex h-[30px] w-[38px] max-md:h-[34px] items-center justify-center rounded-xs text-[13px] font-semibold tracking-[0.05em] uppercase transition-colors duration-150"
      :class="locale === lang ? 'bg-brand text-on-brand' : 'text-muted hover:bg-sunk'"
      :aria-pressed="locale === lang"
      @click="switchLang(lang)"
    >
      {{ lang }}
    </button>
  </span>
</template>
