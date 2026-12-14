<script setup lang="ts">
// "Menurut jenis" (board Aset): what is owned, by kind, as one bar of shares that grows in
// (chart-motion.css: cs-grow), then each kind with its value and its share of the owned
// total; what is owed follows under a line, below zero and in the danger colour. A custom
// kind (D61) is its own row, by its name and in its own colour.
import { computed } from 'vue'
import type { Worth } from '@/lib/assets'
import { kindShares } from '@/lib/holdingLines'
import { formatMoney } from '@/lib/money'

const MIN_SEGMENT_PX = 3 // a tiny share still shows as a sliver

const props = defineProps<{ worth: Worth }>()
const shares = computed(() => kindShares(props.worth))
const ownedShares = computed(() => shares.value.filter((share) => share.side === 'owned'))
</script>

<template>
  <section class="card flex flex-col gap-3.5 px-[22px] py-5" data-test="by-kind">
    <h2 class="m-0 text-xl">{{ $t('assets.byKind.title') }}</h2>
    <div
      v-if="ownedShares.length"
      class="cs-grow flex h-3.5 gap-0.5 overflow-hidden rounded-[7px]"
      role="img"
      :aria-label="$t('assets.byKind.label')"
    >
      <span
        v-for="(share, index) in ownedShares"
        :key="share.key"
        :style="{
          width: `${share.width}%`,
          minWidth: `${MIN_SEGMENT_PX}px`,
          background: share.colour,
          '--i': index + 1,
        }"
      />
    </div>
    <ul class="m-0 flex list-none flex-col p-0 text-sm">
      <li
        v-for="(share, index) in shares"
        :key="`${share.side}-${share.key}`"
        class="grid h-[30px] grid-cols-[10px_minmax(0,1fr)_auto_40px] items-center gap-2.5"
        :class="share.side === 'owed' && shares[index - 1]?.side === 'owned' ? 'mt-1 border-t border-line pt-1' : ''"
        :data-test="`kind-${share.key}`"
      >
        <span class="size-2.5 rounded-[3px]" :style="{ background: share.colour }" />
        <span class="truncate">{{ share.customKind?.name ?? $t(`assets.kinds.${share.kind}`) }}</span>
        <span class="font-semibold" :class="share.side === 'owed' ? 'text-neg' : ''">{{
          formatMoney(share.value, worth.home_currency)
        }}</span>
        <span class="text-right text-muted">{{ share.percent === null ? '' : `${share.percent}%` }}</span>
      </li>
    </ul>
  </section>
</template>
