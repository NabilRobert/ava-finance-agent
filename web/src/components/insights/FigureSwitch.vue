<script setup lang="ts">
// The switch for the month's big number: Total, Keluar or Masuk (lib/cardFigure.ts). It sits
// on the brand colour, on the month card (MonthCard.vue) and in Home's phone header
// (home/HomeFigure.vue). `large` is Home's look: taller, the choice in the light ink;
// otherwise Wawasan's small one, the choice in gold. Not SegmentedControl: its track, gaps
// and corners are drawn differently. Arrow keys move the choice, as in SegmentedControl.
import { CARD_FIGURES, type CardFigure } from '@/lib/cardFigure'
import { stepChoice } from '@/lib/radioGroup'

const props = defineProps<{ large?: boolean }>()
const figure = defineModel<CardFigure>({ required: true })

function choiceLook(isChosen: boolean): string {
  if (!isChosen) return 'font-medium text-on-brand-muted hover:text-on-brand'
  return props.large ? 'bg-on-brand font-bold text-brand' : 'bg-gold font-bold text-on-gold'
}

function step(offset: number, event: KeyboardEvent): void {
  const next = stepChoice(CARD_FIGURES, figure.value, offset, event)
  if (next !== null) figure.value = next
}
</script>

<template>
  <span
    class="flex shrink-0 rounded-xl bg-on-brand/12 p-[3px]"
    role="radiogroup"
    :aria-label="$t('home.card.show')"
    data-test="figure-switch"
  >
    <button
      v-for="option in CARD_FIGURES"
      :key="option"
      type="button"
      role="radio"
      :aria-checked="figure === option"
      :tabindex="figure === option ? 0 : -1"
      class="transition-colors duration-(--dur-ui)"
      :class="[
        large ? 'h-[30px] rounded-[10px] px-3 text-[13px]' : 'rounded-[9px] px-[9px] py-1 text-xs',
        choiceLook(figure === option),
      ]"
      :data-test="`card-${option}`"
      @click="figure = option"
      @keydown.right.prevent="step(1, $event)"
      @keydown.down.prevent="step(1, $event)"
      @keydown.left.prevent="step(-1, $event)"
      @keydown.up.prevent="step(-1, $event)"
    >
      {{ $t(`home.card.figures.${option}`) }}
    </button>
  </span>
</template>
