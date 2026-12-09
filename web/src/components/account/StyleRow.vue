<script setup lang="ts">
// The theme row on the Account page: MOT, DUN, DDO or FF4, for this browser. Light
// or dark is the row above it; the two combine (each theme has its own light and dark).
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { applyStyle, savedStyle, STYLES, type Style } from '@/lib/preferences'
import SegmentedControl from '@/components/SegmentedControl.vue'
import SettingRow from './SettingRow.vue'

const { t } = useI18n()
const style = ref<Style>(savedStyle())
const styles = computed(() => STYLES.map((value) => ({ value, label: t(`account.styles.${value}`) })))

function pickStyle(value: Style): void {
  style.value = value
  applyStyle(value)
}
</script>

<template>
  <SettingRow :label="$t('account.style')" :note="$t('account.styleNote')" data-test="style-row">
    <SegmentedControl
      :model-value="style"
      :options="styles"
      :label="$t('account.style')"
      dense
      @update:model-value="pickStyle"
    />
  </SettingRow>
</template>
