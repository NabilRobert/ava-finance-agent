<script setup lang="ts">
// Yosan's badge for the empty states (boards *Empty): the sun and the bird on a brand-coloured
// circle with the theme's pattern, bobbing, the sun glowing, and gold coins drifting up beside
// it (motion.css: dc-bob, dc-glow, dc-drift; still when motion is reduced). size is the
// badge's width in pixels: 64 on a phone's empty page, 88 on a desktop's, 52 and 72 for the
// admin's empty queue (boards AdminEmpty, DesktopAdminEmpty).
import { computed } from 'vue'

const COINS = [
  { right: -16, bottom: 6, size: 9, delay: 0 },
  { right: -2, bottom: 30, size: 7, delay: 1.6 },
  { right: -26, bottom: 34, size: 6, delay: 3.2 },
]
const LOGO_SHARE = 0.72 // the logo's width as a share of the badge's, from the boards (46 of 64)
const LOGO_ASPECT = 0.4 // the logo's height to its width (its 120×48 view box)

const props = withDefaults(defineProps<{ size?: number }>(), { size: 64 })
const logoWidth = computed(() => Math.round(props.size * LOGO_SHARE))
</script>

<template>
  <span class="relative inline-flex shrink-0">
    <span
      role="img"
      aria-label="Yosan"
      class="dc-bob grid place-items-center rounded-full bg-pattern-brand bg-size-[10px_10px] shadow-[0_0_0_3px_var(--page),0_0_0_4px_var(--line)]"
      :style="{ width: `${size}px`, height: `${size}px` }"
    >
      <svg :width="logoWidth" :height="Math.round(logoWidth * LOGO_ASPECT)" viewBox="0 0 120 48" aria-hidden="true">
        <circle class="dc-glow" cx="60" cy="25" r="21" fill="var(--logo-sun)" />
        <path
          fill-rule="evenodd"
          fill="var(--on-brand)"
          d="M2 8L50 22L55 12L61 9L67 12L63 15L65 22L70 22L118 8L96 24L92 22L84 30L78 28L60 44L42 28L36 30L28 22L24 24Z"
        />
      </svg>
    </span>
    <span
      v-for="coin in COINS"
      :key="coin.delay"
      class="dc-drift absolute rounded-full bg-gold opacity-0 shadow-[inset_0_0_0_1.5px_var(--cat-gold-ink)]"
      :style="{
        right: `${coin.right}px`,
        bottom: `${coin.bottom}px`,
        width: `${coin.size}px`,
        height: `${coin.size}px`,
        animationDelay: `${coin.delay}s`,
      }"
      aria-hidden="true"
    />
  </span>
</template>
