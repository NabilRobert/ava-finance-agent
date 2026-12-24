<script setup lang="ts">
// The drawer's Liquid switch for one owned holding (D103). It shows whether the holding
// counts as liquid now, and whether that is its own answer or its kind's. Flipping it gives
// the holding its own answer; "Follow its kind" sends null to drop it again. Under it, what
// liquid means (D108).
import ToggleSwitch from '@/components/ui/ToggleSwitch.vue'

defineProps<{ isLiquid: boolean; isChosen: boolean; busy?: boolean }>()
defineEmits<{ choose: [isLiquid: boolean | null] }>()
</script>

<template>
  <div class="flex items-center justify-between gap-3" data-test="holding-liquid">
    <div class="flex flex-col">
      <span class="text-[15px] font-semibold">{{ $t('assets.liquid.switch') }}</span>
      <span class="text-[13px] text-muted">
        {{ isChosen ? $t('assets.liquid.ownChoice') : $t('assets.liquid.followsKind') }}
        <button
          v-if="isChosen"
          type="button"
          class="font-semibold text-brand-ink"
          :disabled="busy"
          data-test="follow-kind"
          @click="$emit('choose', null)"
        >
          · {{ $t('assets.liquid.followKind') }}
        </button>
      </span>
      <span class="text-[13px] text-muted" data-test="liquid-meaning">{{ $t('assets.liquid.meaning') }}</span>
      <span class="text-[13px] text-muted" data-test="liquid-can-switch">{{ $t('assets.liquid.canSwitch') }}</span>
    </div>
    <ToggleSwitch
      :model-value="isLiquid"
      :label="$t('assets.liquid.switch')"
      data-test="holding-liquid-switch"
      @update:model-value="(next: boolean) => $emit('choose', next)"
    />
  </div>
</template>
