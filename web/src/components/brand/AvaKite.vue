<script setup lang="ts">
// Ava's mark, "the kite", from the design: a Javan hawk-eagle (elang Jawa) cut from one
// sheet of ink, long flat wings, three stepped feathers, head turned to one side. It takes
// the text colour; size it by width (the height follows, 120 × 48).
//
// The MOT theme's logo is the same bird in front of a poster sun: a gold disc with crimson
// stripes, and the part of the bird inside the sun in deep navy, so the mark reads on any
// background (cream page, navy cover, dark mode). The sun's colours come from theme-mot.css
// (--logo-sun, --logo-stripe, --logo-inner); in the classic theme they're unset, so the sun
// is transparent and the bird is all one colour, exactly as before.
import { useId } from 'vue'

const KITE_PATH =
  'M2 8L50 22L55 12L61 9L67 12L63 15L65 22L70 22L118 8L96 24L92 22L84 30L78 28L60 44L42 28L36 30L28 22L24 24Z ' +
  'M59.2 13a1.3 1.3 0 1 0 2.6 0a1.3 1.3 0 1 0-2.6 0Z'
// The sun sits behind the body, rising above the shoulders; its stripes thicken downwards.
const SUN = { cx: 60, cy: 25, r: 21 }
const STRIPES = [
  { y: 32, height: 2.2 },
  { y: 36.2, height: 3 },
  { y: 41.2, height: 5 },
]
// Two logos on one page each need their own clip path.
const sunClipId = `kite-sun-${useId()}`
</script>

<template>
  <svg viewBox="0 0 120 48" fill="currentColor" class="h-auto shrink-0" aria-hidden="true">
    <clipPath :id="sunClipId">
      <circle :cx="SUN.cx" :cy="SUN.cy" :r="SUN.r" />
    </clipPath>
    <circle :cx="SUN.cx" :cy="SUN.cy" :r="SUN.r" fill="var(--logo-sun, transparent)" />
    <g :clip-path="`url(#${sunClipId})`" fill="var(--logo-stripe, transparent)">
      <rect v-for="stripe in STRIPES" :key="stripe.y" x="0" :y="stripe.y" width="120" :height="stripe.height" />
    </g>
    <path fill-rule="evenodd" :d="KITE_PATH" />
    <path fill-rule="evenodd" :d="KITE_PATH" :clip-path="`url(#${sunClipId})`" fill="var(--logo-inner, currentColor)" />
  </svg>
</template>
