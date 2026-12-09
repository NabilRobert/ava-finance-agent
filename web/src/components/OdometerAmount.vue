<script setup lang="ts">
// A big amount that rolls in like an odometer, digit by digit (boards Main, Desktop; motion.css:
// .odo-d). Each digit is a column 0–9 moved to its value; the invisible digit beside it keeps
// the width. Digits are matched from the right (units with units), so when the amount changes
// each one rolls from its old value to its new one. While isLoading, the amount's shape shows
// as zeros, pulsing, and rolls to the real figure once it arrives (pass the shape as `text`:
// lib/money.ts loadingAmount). Screen readers get the plain amount, and nothing while loading.
// The digits shrink to fit their card's width (the nearest @container), so ten loading zeros
// fit a phone, and ease back to full size when the shorter real figure arrives. With reduced
// motion the digits just stand.
import { computed } from 'vue'

const props = defineProps<{ text: string; isLoading?: boolean }>()
// Each character, its key counted from the right, and for a digit its place among the
// digits (its delay).
const parts = computed(() => {
  const chars = [...(props.isLoading ? props.text.replace(/\d/g, '0') : props.text)]
  let digits = 0
  return chars.map((char, index) => {
    const isDigit = char >= '0' && char <= '9'
    return { char, isDigit, order: isDigit ? digits++ : -1, key: `${chars.length - index}-${isDigit}` }
  })
})
const DIGITS = ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9']
const GLYPH_EM = 0.64 // a character's width in the display face, measured: 15 at 42px ≈ 400px
// At most the container's width: each character takes GLYPH_EM of the font size.
const fitSize = computed(() => `min(1em, ${(100 / (parts.value.length * GLYPH_EM)).toFixed(2)}cqi)`)
</script>

<template>
  <span :aria-busy="isLoading || undefined">
    <span v-if="!isLoading" class="sr-only">{{ text }}</span>
    <span
      aria-hidden="true"
      class="transition-[font-size] duration-500"
      :class="isLoading ? 'animate-breathe' : ''"
      :style="{ fontSize: fitSize }"
      data-test="odometer"
      ><template v-for="part in parts" :key="part.key">
        <span v-if="part.isDigit" class="odo-d" :style="{ '--v': part.char, '--n': part.order }"
          ><i>{{ part.char }}</i
          ><b
            ><span v-for="digit in DIGITS" :key="digit">{{ digit }}</span></b
          ></span
        ><span v-else>{{ part.char }}</span>
      </template></span
    >
  </span>
</template>
