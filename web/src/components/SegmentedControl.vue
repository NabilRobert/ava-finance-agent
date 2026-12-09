<script setup lang="ts" generic="T extends string | number">
// A row of choices where one is on (component sheet: SegmentedControl): a sunk track with
// the chosen option on the brand colour. dense is the small track (currency, language,
// Account rows: 32px options); stretch fills the width with equal options; onBrand sits
// on the brand colour (Home's business header): a faint track, the choice in the light ink.
// Arrow keys move the choice, as a radio group should.
import type { Option } from '@/lib/options'

const props = defineProps<{
  options: Option<T>[]
  label: string
  stretch?: boolean
  dense?: boolean
  onBrand?: boolean
}>()
const model = defineModel<T>({ required: true })

function choiceLook(isChosen: boolean): string {
  if (props.onBrand) return isChosen ? 'bg-on-brand font-bold text-brand' : 'font-semibold text-on-brand-muted'
  return isChosen ? 'bg-brand font-bold text-on-brand' : 'font-medium text-ink hover:bg-card'
}

function step(offset: number, event: KeyboardEvent): void {
  const index = props.options.findIndex((option) => option.value === model.value)
  const next = props.options[(index + offset + props.options.length) % props.options.length]
  if (!next) return
  model.value = next.value
  const group = (event.currentTarget as HTMLElement).closest('[role=radiogroup]')
  group?.querySelectorAll<HTMLElement>('[role=radio]')[props.options.indexOf(next)]?.focus()
}
</script>

<template>
  <div
    class="flex shrink-0 gap-0.5"
    :class="[
      onBrand ? 'bg-on-brand/10' : 'bg-sunk',
      stretch ? 'w-full' : '',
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
      class="flex items-center justify-center whitespace-nowrap transition-colors duration-(--dur-ui)"
      :class="[
        dense ? 'h-8 rounded-[11px] px-2.5 text-[13px]' : 'h-9 rounded-xl px-4 text-sm',
        choiceLook(model === option.value),
        stretch ? 'flex-1' : '',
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
