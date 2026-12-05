<script setup lang="ts">
// The month at a glance on the brand card: what's left, then spent and earned.
import { formatMoney } from '@/lib/money'

defineProps<{ label: string; spent: number; earned: number }>()
</script>

<template>
  <section class="flex flex-col gap-3 rounded-xs bg-brand px-[22px] py-5 text-white md:gap-[18px] md:px-8 md:py-7">
    <span class="text-[13px] tracking-[0.06em] text-on-brand-muted uppercase md:text-[15px]">{{ label }}</span>
    <span class="text-[38px] leading-none font-semibold tracking-[-0.02em] md:text-[56px]" data-test="net">
      {{ formatMoney(earned - spent, 'IDR') }}
    </span>
    <div class="flex gap-6 text-[15px] md:gap-10 md:text-[17px]">
      <span class="flex flex-col gap-0.5">
        <span class="text-sm text-on-brand-muted">{{ $t('common.spending') }}</span
        >{{ formatMoney(spent, 'IDR') }}
      </span>
      <span class="flex flex-col gap-0.5">
        <span class="text-sm text-on-brand-muted">{{ $t('common.income') }}</span>
        <span class="text-mint">+{{ formatMoney(earned, 'IDR') }}</span>
      </span>
    </div>
  </section>
</template>
