<script setup lang="ts">
// Ava's mark, "the kite", from the design: a Javan hawk-eagle (elang Jawa) cut from one
// sheet of ink, long flat wings, three stepped feathers, head turned to one side. It takes
// the text colour; size it by width (the height follows, 120 × 48).
const KITE_PATH =
  'M2 8L50 22L55 12L61 9L67 12L63 15L65 22L70 22L118 8L96 24L92 22L84 30L78 28L60 44L42 28L36 30L28 22L24 24Z ' +
  'M59.2 13a1.3 1.3 0 1 0 2.6 0a1.3 1.3 0 1 0-2.6 0Z'
</script>

<template>
  <svg viewBox="0 0 120 48" fill="currentColor" class="h-auto shrink-0" aria-hidden="true">
    <path fill-rule="evenodd" :d="KITE_PATH" />
  </svg>
</template>
