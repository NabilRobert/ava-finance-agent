<script setup lang="ts">
// ID / EN / JA: the interface language, remembered in this browser. A small segmented
// control on the sunk track, as in the sidebar's foot; roomy is More's larger one (board More),
// onBrand the one on a brand header, its choice in gold (board Terms).
import { useI18n } from 'vue-i18n'
import { switchLang } from '@/i18n'
import { LANGS } from '@/lib/preferences'

const props = defineProps<{ roomy?: boolean; onBrand?: boolean }>()
const { locale } = useI18n()

function choiceLook(isChosen: boolean): string {
  if (props.onBrand) return isChosen ? 'bg-gold font-bold text-on-gold' : 'font-semibold text-on-brand-muted'
  return isChosen ? 'bg-brand font-bold text-on-brand' : 'font-semibold text-muted hover:bg-card'
}
</script>

<template>
  <span
    class="flex shrink-0 gap-0.5"
    :class="[roomy ? 'rounded-[14px] p-1' : 'rounded-[12px] p-[3px]', onBrand ? 'bg-on-brand/12' : 'bg-sunk']"
    title="Bahasa / Language / 言語"
  >
    <button
      v-for="lang in LANGS"
      :key="lang"
      class="flex items-center justify-center uppercase transition-colors duration-(--dur-ui)"
      :class="[
        roomy ? 'h-8 w-10 rounded-[10px] text-[13px] tracking-[0.05em]' : 'h-7 rounded-[9px] px-[9px] text-xs',
        choiceLook(locale === lang),
      ]"
      :aria-pressed="locale === lang"
      @click="switchLang(lang)"
    >
      {{ lang }}
    </button>
  </span>
</template>
