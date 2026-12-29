<script setup lang="ts">
// One on/off filter on Proses Yosan and the Logs page ("only problems", "only the AI's"):
// a chip on a phone, a switch with its words on a desktop (ActivityFilters.vue).
import ToggleSwitch from '@/components/ui/ToggleSwitch.vue'

defineProps<{ label: string }>()
const isOn = defineModel<boolean>({ required: true })
</script>

<template>
  <label
    class="flex h-[34px] items-center gap-2 rounded-xl border border-line bg-card pr-3 pl-1.5 font-semibold md:ml-1.5 md:h-auto md:border-0 md:bg-transparent md:p-0"
  >
    <ToggleSwitch v-model="isOn" :label="label" small-on-phone />
    {{ label }}
  </label>
</template>
