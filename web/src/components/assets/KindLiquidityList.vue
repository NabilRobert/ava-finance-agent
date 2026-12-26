<script setup lang="ts">
// Account's switches for Yosan's own owned kinds (D103): each kind with whether it counts as
// liquid for the person, beside the switch their own kinds already have (D95). The rows and
// their answers come in as props; flipping one asks the parent to keep it.
import type { HoldingKind } from '@/lib/holdingKinds'
import ProblemNote from '@/components/ui/ProblemNote.vue'
import ToggleSwitch from '@/components/ui/ToggleSwitch.vue'

export interface KindLiquidityRow {
  kind: HoldingKind
  label: string
  isLiquid: boolean
}

defineProps<{ rows: KindLiquidityRow[]; busy?: boolean; problem?: string }>()
defineEmits<{ choose: [kind: HoldingKind, isLiquid: boolean] }>()
</script>

<template>
  <section class="card flex flex-col gap-3 rounded-3xl px-4 py-4 md:px-6" data-test="kind-liquidity">
    <h3 class="m-0 text-[15px] font-bold">{{ $t('assets.liquid.fixedTitle') }}</h3>
    <p class="m-0 text-sm text-muted" data-test="liquid-meaning">{{ $t('assets.liquid.meaning') }}</p>
    <p class="m-0 text-sm text-muted" data-test="liquid-can-switch">{{ $t('assets.liquid.canSwitch') }}</p>
    <ul class="m-0 flex list-none flex-col p-0" :aria-busy="busy">
      <li v-for="row in rows" :key="row.kind" class="flex min-h-11 items-center justify-between gap-3">
        <span class="text-[15px]">{{ row.label }}</span>
        <ToggleSwitch
          :model-value="row.isLiquid"
          :label="$t('assets.liquid.switchFor', { kind: row.label })"
          :data-test="`liquid-${row.kind}`"
          @update:model-value="(isLiquid: boolean) => $emit('choose', row.kind, isLiquid)"
        />
      </li>
    </ul>
    <ProblemNote v-if="problem" :text="problem" />
  </section>
</template>
