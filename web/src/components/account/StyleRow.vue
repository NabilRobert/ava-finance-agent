<script setup lang="ts">
// The theme row on the Account page: the classic ledger or MOT, for this browser. Light or
// dark is the row above it; the two combine (MOT has its own light and its own dark).
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { applyStyle, savedStyle, type Style } from '@/lib/preferences'
import SegmentedControl from '@/components/SegmentedControl.vue'

const { t } = useI18n()
const style = ref<Style>(savedStyle())
const styles = computed(() =>
  (['ledger', 'mot'] as Style[]).map((value) => ({ value, label: t(`account.styles.${value}`) })),
)

function pickStyle(value: Style): void {
  style.value = value
  applyStyle(value)
}
</script>

<template>
  <div
    class="flex flex-col gap-2.5 border-t border-line py-3.5 md:flex-row md:items-center md:gap-4"
    data-test="style-row"
  >
    <span class="flex flex-1 flex-col">
      <span class="text-[17px]">{{ $t('account.style') }}</span>
      <span class="text-sm text-muted max-md:hidden">{{ $t('account.styleNote') }}</span>
    </span>
    <SegmentedControl
      :model-value="style"
      class="md:w-auto"
      :options="styles"
      :label="$t('account.style')"
      stretch
      @update:model-value="pickStyle"
    />
  </div>
</template>
