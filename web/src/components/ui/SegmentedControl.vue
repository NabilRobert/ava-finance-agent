<script setup lang="ts" generic="T extends string | number">
// A row of choices where one is on (component sheet: SegmentedControl): a sunk track with
// the chosen option on the brand colour. dense is the small track (currency, language,
// Account rows: 32px options); stretch fills the width with equal options; onBrand sits
// on the brand colour (Home's business header): a faint track, the choice in the light ink.
// Arrow keys move the choice, as a radio group should. On a phone, stretched options may
// shrink and wrap their label onto two lines (a minimum height, not a fixed one), so larger
// text doesn't push the last option off screen. On a desktop they keep one line at the fixed
// height, as the boards draw them: an admin filter's "Members 0" never breaks.
// scrollsOnPhone is for filter strips: on a phone the options keep one line at their full
// width and the track scrolls sideways inside itself when they outgrow the screen, rather
// than widening the page. A desktop is unchanged.
import type { Option } from '@/lib/options'
import { stepChoice } from '@/lib/radioGroup'

const props = defineProps<{
  options: Option<T>[]
  label: string
  stretch?: boolean
  dense?: boolean
  onBrand?: boolean
  scrollsOnPhone?: boolean
}>()
const model = defineModel<T>({ required: true })

function choiceLook(isChosen: boolean): string {
  if (props.onBrand) return isChosen ? 'bg-on-brand font-bold text-brand' : 'font-semibold text-on-brand-muted'
  return isChosen ? 'bg-brand font-bold text-on-brand' : 'font-medium text-ink hover:bg-card'
}

function step(offset: number, event: KeyboardEvent): void {
  const values = props.options.map((option) => option.value)
  const next = stepChoice(values, model.value, offset, event)
  if (next !== null) model.value = next
}
</script>

<template>
  <div
    class="flex shrink-0 gap-0.5"
    :class="[
      onBrand ? 'bg-on-brand/10' : 'bg-sunk',
      stretch ? 'w-full' : '',
      scrollsOnPhone ? 'max-md:max-w-full max-md:overflow-x-auto' : '',
      dense ? 'rounded-[14px] p-[3px]' : 'rounded-2xl p-1',
    ]"
    role="radiogroup"
    :aria-label="label"
  >
    <button
      v-for="option in options"
      :key="String(option.value)"
      type="button"
      role="radio"
      :aria-checked="model === option.value"
      :tabindex="model === option.value ? 0 : -1"
      class="flex items-center justify-center transition-colors duration-(--dur-ui)"
      :class="[
        dense ? 'rounded-[11px] px-2.5 text-[13px]' : 'rounded-xl px-4 text-sm',
        stretch
          ? 'flex-1 max-md:min-w-0 max-md:px-2 max-md:text-center max-md:leading-tight md:whitespace-nowrap'
          : 'whitespace-nowrap',
        stretch ? (dense ? 'min-h-8 md:h-8' : 'min-h-9 md:h-9') : dense ? 'h-8' : 'h-9',
        scrollsOnPhone ? 'max-md:shrink-0 max-md:basis-auto max-md:whitespace-nowrap' : '',
        choiceLook(model === option.value),
      ]"
      @click="model = option.value"
      @keydown.right.prevent="step(1, $event)"
      @keydown.down.prevent="step(1, $event)"
      @keydown.left.prevent="step(-1, $event)"
      @keydown.up.prevent="step(-1, $event)"
    >
      {{ option.label }}
    </button>
  </div>
</template>
