<script setup lang="ts">
// The design's on/off switch: a brand-coloured track with a white knob. `large` is the
// phone sheet's 44×26.
const isOn = defineModel<boolean>({ required: true })
defineProps<{ label: string; large?: boolean }>()
</script>

<template>
  <button
    type="button"
    role="switch"
    class="relative shrink-0 rounded-xs transition-colors duration-(--dur-ui)"
    :class="[large ? 'h-[26px] w-11' : 'h-[22px] w-9', isOn ? 'bg-brand' : 'bg-line']"
    :aria-checked="isOn"
    :aria-label="label"
    @click="isOn = !isOn"
  >
    <span
      class="absolute top-[3px] rounded-full bg-white transition-[left] duration-(--dur-ui)"
      :class="[large ? 'size-5' : 'size-4', isOn ? (large ? 'left-[21px]' : 'left-[17px]') : 'left-[3px]']"
    />
  </button>
</template>
