<script setup lang="ts">
// A small burst of dots and squares off a success heading (board SetupSuccess): each piece
// pops out to its own spot and fades. Decoration only; it plays once, and not at all when
// motion is reduced (motion.css .ok-dot). Place it inside a positioned parent.
interface Piece {
  dx: number // px from the burst's centre, from the board
  dy: number
  color: string
  isRound: boolean
}

const PIECES: Piece[] = [
  { dx: -30, dy: -20, color: 'var(--gold)', isRound: true },
  { dx: 26, dy: -24, color: 'var(--color-teal)', isRound: false },
  { dx: 34, dy: 8, color: 'var(--color-plum)', isRound: true },
  { dx: -24, dy: 16, color: 'var(--on-brand)', isRound: false },
  { dx: 4, dy: -34, color: 'var(--gold)', isRound: false },
  { dx: -6, dy: 26, color: 'var(--color-teal)', isRound: true },
]
</script>

<template>
  <span class="pointer-events-none absolute z-[3] size-0" aria-hidden="true">
    <span
      v-for="(piece, index) in PIECES"
      :key="index"
      class="ok-dot absolute -top-1 -left-1 size-2"
      :class="piece.isRound ? 'rounded-full' : 'rounded-[2px]'"
      :style="{ background: piece.color, '--dx': `${piece.dx}px`, '--dy': `${piece.dy}px` }"
    />
  </span>
</template>
