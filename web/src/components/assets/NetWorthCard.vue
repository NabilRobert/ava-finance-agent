<script setup lang="ts">
// Net worth on the brand card (boards Aset, DesktopAset, AsetEmpty): the day it's for, the
// figure rolling in like an odometer, what is owned and owed under it (with what is owed as
// a percent of what is owned), and how many holdings
// are left out for want of a price (D54: nothing is made up). `emptyNote` replaces the owned
// and owed line before there are any holdings.
import { Info } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatMoney, type Currency } from '@/lib/money'
import { dayWithYear } from '@/lib/month'
import { percentText, ratioPercent } from '@/lib/shares'
import OdometerAmount from '@/components/ui/OdometerAmount.vue'

const props = defineProps<{
  day: string
  net: number
  owned: number
  owed: number
  excluded: number
  currency: Currency
  emptyNote?: string
}>()
const { locale, t } = useI18n()
const dayText = computed(() => dayWithYear(props.day, locale.value))
// What is owed against what is owned, not a share of it: it can pass 100%.
const owedShare = computed(() => {
  const percent = ratioPercent(props.owed, props.owned)
  return percent === null || props.owed === 0 ? null : t('assets.card.owedShare', { pct: percentText(percent, t) })
})
</script>

<template>
  <section
    class="@container flex flex-col gap-3 rounded-3xl bg-pattern-brand p-5 text-on-brand md:gap-4 md:rounded-[28px] md:px-8 md:py-7"
    data-test="net-worth"
  >
    <span class="kicker text-on-brand-muted!">{{ $t('assets.card.day', { day: dayText }) }}</span>
    <OdometerAmount
      class="font-display text-[clamp(28px,11cqi,35px)] leading-[1.08] whitespace-nowrap md:text-[52px]"
      :text="formatMoney(net, currency)"
      data-test="net"
    />
    <span v-if="emptyNote" class="text-[14.5px] leading-[1.45]">{{ emptyNote }}</span>
    <!-- Two amounts near the cap don't fit side by side with larger text on a phone: the
         second drops under the first. -->
    <div v-else class="flex flex-wrap gap-x-7 gap-y-2 text-[17px] font-bold md:gap-10">
      <span class="flex flex-col gap-0.5">
        <span class="text-sm font-medium text-on-brand-muted">{{ $t('assets.sides.owned') }}</span>
        <span class="text-mint" data-test="owned">{{ formatMoney(owned, currency) }}</span>
      </span>
      <span class="flex flex-col gap-0.5">
        <span class="text-sm font-medium text-on-brand-muted">{{ $t('assets.sides.owed') }}</span>
        <span class="text-neg-on-brand" data-test="owed">{{ formatMoney(owed, currency) }}</span>
        <span v-if="owedShare" class="text-[13px] font-semibold text-on-brand-muted" data-test="owed-share">{{
          owedShare
        }}</span>
      </span>
    </div>
    <span
      v-if="excluded > 0 && !emptyNote"
      class="inline-flex items-center gap-1.5 self-start rounded-[14px] bg-gold/18 px-3 py-[5px] text-[13px] font-semibold text-gold"
      data-test="excluded"
    >
      <Info class="size-3.5" aria-hidden="true" />{{ $t('assets.card.excluded', { n: excluded }, excluded) }}
    </span>
  </section>
</template>
