<script setup lang="ts">
// A big amount that rolls in like an odometer, digit by digit (boards Main, Desktop; motion.css:
// .odo-d). Each digit is a column 0–9 moved to its value; the invisible digit beside it keeps
// the width. A digit keeps its place when the amount changes, so it rolls to its new value.
// Screen readers get the plain amount. With reduced motion the digits just stand.
import { computed } from 'vue'

const props = defineProps<{ text: string }>()
// Each character, and for a digit its place among the digits (its delay).
const parts = computed(() => {
  let digits = 0
  return [...props.text].map((char) => {
    const isDigit = char >= '0' && char <= '9'
    return { char, isDigit, order: isDigit ? digits++ : -1 }
  })
})
const DIGITS = ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9']
</script>

<template>
  <span>
    <span class="sr-only">{{ text }}</span>
    <span aria-hidden="true"
      ><template v-for="(part, index) in parts" :key="`${index}-${part.isDigit}`">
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
