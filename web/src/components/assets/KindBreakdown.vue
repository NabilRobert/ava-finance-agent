<script setup lang="ts">
// "Menurut jenis" (board Aset): what is owned, by kind, as one bar of shares that grows in
// (chart-motion.css: cs-grow), then each kind with its value and its share of the owned
// total, grouped under "Liquid" and "Non-liquid" with each group's total and share (D95), and
// a line on what liquid means; what is owed follows under a line, below zero, in the
// danger colour. A custom kind (D61) is its own row, by its name and in its own colour.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Worth } from '@/lib/assets'
import { fixedKindName } from '@/lib/customKinds'
import { kindShares, liquidParts, type KindShare, type LiquidPart } from '@/lib/holdingLines'
import { formatMoney } from '@/lib/money'
import { percentText } from '@/lib/shares'

// One row of the list: a group's heading (part) or a kind (share). isFirstOwed draws the
// line above what is owed.
interface Row {
  key: string
  part?: LiquidPart
  share?: KindShare
  isFirstOwed?: boolean
}

const MIN_SEGMENT_PX = 3 // a tiny share still shows as a sliver

const props = defineProps<{ worth: Worth }>()
const { t } = useI18n()
const shares = computed(() => kindShares(props.worth))
// A kind as the person knows it: their own kind's name, or Yosan's word for it.
const kindLabel = (share: KindShare): string =>
  share.customKind?.name ?? fixedKindName(share.kind, props.worth.custom_kinds, t)
const ownedShares = computed(() => shares.value.filter((share) => share.side === 'owned'))
const owedShares = computed(() => shares.value.filter((share) => share.side === 'owed'))

// Each group with kinds in it, its heading first; then what is owed.
const rows = computed<Row[]>(() => {
  const listed: Row[] = []
  for (const part of liquidParts(props.worth)) {
    const isLiquid = part.key === 'liquid'
    const inGroup = ownedShares.value.filter((share) => share.isLiquid === isLiquid)
    if (!inGroup.length) continue
    listed.push({ key: `group-${part.key}`, part })
    for (const share of inGroup) listed.push({ key: `owned-${share.key}-${part.key}`, share })
  }
  owedShares.value.forEach((share, index) => {
    listed.push({ key: `owed-${share.key}`, share, isFirstOwed: index === 0 && listed.length > 0 })
  })
  return listed
})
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
        :key="`${share.key}-${share.isLiquid}`"
        :title="`${kindLabel(share)} · ${percentText(share.percent, t)}`"
        :data-test="`segment-${share.key}`"
        :style="{
          width: `${share.width}%`,
          minWidth: `${MIN_SEGMENT_PX}px`,
          background: share.colour,
          '--i': index + 1,
        }"
      />
    </div>
    <ul class="m-0 flex list-none flex-col p-0 text-sm">
      <template v-for="row in rows" :key="row.key">
        <li
          v-if="row.part"
          class="grid h-[30px] grid-cols-[minmax(0,1fr)_auto_40px] items-center gap-2.5 font-semibold"
          :data-test="`group-${row.part.key}`"
        >
          <span class="truncate">{{ $t(`assets.liquid.${row.part.key}`) }}</span>
          <span>{{ formatMoney(row.part.value, worth.home_currency) }}</span>
          <span class="text-right text-muted">{{ percentText(row.part.percent, t) }}</span>
        </li>
        <li
          v-else-if="row.share"
          class="grid h-[30px] grid-cols-[10px_minmax(0,1fr)_auto_40px] items-center gap-2.5"
          :class="row.isFirstOwed ? 'mt-1 border-t border-line pt-1' : ''"
          :data-test="`kind-${row.share.key}`"
        >
          <span class="size-2.5 rounded-[3px]" :style="{ background: row.share.colour }" />
          <span class="truncate">{{ kindLabel(row.share) }}</span>
          <span class="font-semibold" :class="row.share.side === 'owed' ? 'text-neg' : ''">{{
            formatMoney(row.share.value, worth.home_currency)
          }}</span>
          <span class="text-right text-muted">{{ percentText(row.share.percent, t) }}</span>
        </li>
      </template>
    </ul>
    <p v-if="ownedShares.length" class="m-0 text-[13px] leading-[1.45] text-muted" data-test="liquid-note">
      {{ $t('assets.liquid.note', { meaning: $t('assets.liquid.meaning') }) }}
    </p>
  </section>
</template>
