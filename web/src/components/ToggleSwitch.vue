<script setup lang="ts">
// The on/off switch (component sheet: ToggleSwitch): 44×26, the brand colour with a gold
// knob when on, the line colour with a card-coloured knob when off. smallOnPhone makes it
// 34×22 on a phone, inside a filter chip (board Activity).
const isOn = defineModel<boolean>({ required: true })
defineProps<{ label: string; smallOnPhone?: boolean }>()

// The knob's place: at the left when off, against the right edge (3px in) when on.
function knobLeft(isOn: boolean, smallOnPhone: boolean): string {
  if (!isOn) return 'left-[3px]'
  return smallOnPhone ? 'left-[21px] max-md:left-[15px]' : 'left-[21px]'
}
</script>

<template>
  <button
    type="button"
    role="switch"
    class="relative shrink-0 transition-colors duration-(--dur-ui)"
    :class="[
      isOn ? 'bg-brand' : 'bg-line',
      'h-[26px] w-11 rounded-[13px]',
      smallOnPhone ? 'max-md:h-[22px] max-md:w-[34px] max-md:rounded-[11px]' : '',
    ]"
    :aria-checked="isOn"
    :aria-label="label"
    @click="isOn = !isOn"
  >
    <span
      class="absolute top-[3px] rounded-full transition-[left,background-color] duration-(--dur-ui)"
      :class="[
        isOn ? 'bg-gold' : 'bg-card',
        smallOnPhone ? 'size-5 max-md:size-4' : 'size-5',
        knobLeft(isOn, smallOnPhone === true),
      ]"
    />
  </button>
</template>
