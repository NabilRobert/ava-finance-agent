<script setup lang="ts">
// ID / EN / JA: the interface language, remembered in this browser. A small segmented
// control on the sunk track, as in the sidebar's foot; roomy is More's larger one (board More).
import { useI18n } from 'vue-i18n'
import { switchLang } from '@/i18n'
import { LANGS } from '@/lib/preferences'

defineProps<{ roomy?: boolean }>()
const { locale } = useI18n()
</script>

<template>
  <span
    class="flex shrink-0 gap-0.5 bg-sunk"
    :class="roomy ? 'rounded-[14px] p-1' : 'rounded-[12px] p-[3px]'"
    title="Bahasa / Language / 言語"
  >
    <button
      v-for="lang in LANGS"
      :key="lang"
      class="flex items-center justify-center uppercase transition-colors duration-(--dur-ui)"
      :class="[
        roomy ? 'h-8 w-10 rounded-[10px] text-[13px] tracking-[0.05em]' : 'h-7 rounded-[9px] px-[9px] text-xs',
        locale === lang ? 'bg-brand font-bold text-on-brand' : 'font-semibold text-muted hover:bg-card',
      ]"
      :aria-pressed="locale === lang"
      @click="switchLang(lang)"
    >
      {{ lang }}
    </button>
  </span>
</template>
