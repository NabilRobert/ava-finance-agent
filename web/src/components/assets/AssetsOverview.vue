<script setup lang="ts">
// The Assets page with holdings (boards Aset, DesktopAset): the net worth card, the liquid and
// non-liquid totals under it as two stat tiles (D95, once something is owned), the share of
// each kind, the history line, what is owned and what is owed, and where prices come from.
// A phone stacks them in the board's order; a wide screen puts the card and the lists on the
// left and the breakdown and history on the right (each column `contents` on a phone, so
// `order` sets the stack). The page's own row about the holdings (the way to the Google Sheet) fills
// `beside`: under the net worth card on a phone, under the history on a wide screen.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Worth, WorthHistory, WorthLine } from '@/lib/assets'
import { linesOn, liquidParts } from '@/lib/holdingLines'
import { percentText } from '@/lib/shares'
import { formatMoney } from '@/lib/money'
import StatTiles, { type StatTile } from '@/components/ui/StatTiles.vue'
import HoldingList from './HoldingList.vue'
import KindBreakdown from './KindBreakdown.vue'
import NetWorthCard from './NetWorthCard.vue'
import PriceSources from './PriceSources.vue'
import NetWorthHistory from './NetWorthHistory.vue'

const props = defineProps<{ worth: Worth; history: WorthHistory; newId?: string | null }>()
const emit = defineEmits<{ open: [line: WorthLine] }>()
const owned = computed(() => linesOn(props.worth, 'owned'))
const owed = computed(() => linesOn(props.worth, 'owed'))
const { t } = useI18n()
const liquidTiles = computed<StatTile[]>(() =>
  liquidParts(props.worth).map((part) => ({
    key: part.key,
    label: t(`assets.liquid.${part.key}`),
    value: formatMoney(part.value, props.worth.home_currency),
    note: t('assets.liquid.share', { pct: percentText(part.percent, t) }),
  })),
)
</script>

<template>
  <div class="flex flex-col gap-4 lg:grid lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] lg:items-start lg:gap-x-9">
    <div class="contents lg:flex lg:flex-col lg:gap-6">
      <NetWorthCard
        class="order-1"
        :day="worth.day"
        :net="worth.net"
        :owned="worth.owned"
        :owed="worth.owed"
        :excluded="worth.excluded"
        :currency="worth.home_currency"
      />
      <StatTiles v-if="worth.owned > 0" class="order-2" :tiles="liquidTiles" />
      <HoldingList
        v-if="owned.length"
        class="order-4"
        side="owned"
        :lines="owned"
        :total="worth.owned"
        :currency="worth.home_currency"
        :custom-kinds="worth.custom_kinds"
        :new-id="newId"
        @open="emit('open', $event)"
      />
      <HoldingList
        v-if="owed.length"
        class="order-5"
        side="owed"
        :lines="owed"
        :total="worth.owed"
        :currency="worth.home_currency"
        :custom-kinds="worth.custom_kinds"
        :new-id="newId"
        @open="emit('open', $event)"
      />
      <PriceSources class="order-6" :worth="worth" />
    </div>
    <div class="contents lg:flex lg:flex-col lg:gap-6">
      <KindBreakdown class="order-2" :worth="worth" />
      <NetWorthHistory v-if="history.points.length" class="order-3" :history="history" />
      <div v-if="$slots.beside" class="order-1"><slot name="beside" /></div>
    </div>
  </div>
</template>
