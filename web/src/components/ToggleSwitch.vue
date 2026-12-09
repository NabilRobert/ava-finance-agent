<script setup lang="ts">
// The on/off switch (component sheet: ToggleSwitch): 44×26, the brand colour with a gold
// knob when on, the line colour with a card-coloured knob when off.
const isOn = defineModel<boolean>({ required: true })
defineProps<{ label: string }>()
</script>

<template>
  <button
    type="button"
    role="switch"
    class="relative h-[26px] w-11 shrink-0 rounded-[13px] transition-colors duration-(--dur-ui)"
    :class="isOn ? 'bg-brand' : 'bg-line'"
    :aria-checked="isOn"
    :aria-label="label"
    @click="isOn = !isOn"
  >
    <span
      class="absolute top-[3px] size-5 rounded-full transition-[left,background-color] duration-(--dur-ui)"
      :class="isOn ? 'left-[21px] bg-gold' : 'left-[3px] bg-card'"
    />
  </button>
</template>
