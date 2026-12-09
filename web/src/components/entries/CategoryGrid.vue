<script setup lang="ts">
// The category picker (board Kategori): a 4-column grid of round 56px icons, each on its
// category's tint with its name under it; the chosen one fills with the category's colour
// and gets a brand ring. A radio group: arrow keys move the choice; a tap, Enter or Space
// also says "picked", so a sheet can close then and not on every arrow press. Used wherever
// a phone picks a category (the edit drawer's category button, the category sheet).
import { lookOf } from '@/lib/categories'

const props = defineProps<{ categories: string[]; label: string }>()
const chosen = defineModel<string>({ required: true })
const emit = defineEmits<{ picked: [category: string] }>()

function pick(category: string): void {
  chosen.value = category
  emit('picked', category)
}

function step(offset: number, event: KeyboardEvent): void {
  const index = props.categories.indexOf(chosen.value)
  const count = props.categories.length
  const next = props.categories[(index + offset + count) % count]
  if (!next) return
  chosen.value = next
  const group = (event.currentTarget as HTMLElement).closest('[role=radiogroup]')
  group?.querySelectorAll<HTMLElement>('[role=radio]')[props.categories.indexOf(next)]?.focus()
}
</script>

<template>
  <div class="grid grid-cols-4 gap-x-1.5 gap-y-3.5" role="radiogroup" :aria-label="label">
    <button
      v-for="category in categories"
      :key="category"
      type="button"
      role="radio"
      class="flex min-w-0 flex-col items-center gap-1.5 text-[13px] font-semibold"
      :class="category === chosen ? 'text-ink' : 'text-muted'"
      :aria-checked="category === chosen"
      :tabindex="category === chosen || (!chosen && category === categories[0]) ? 0 : -1"
      :data-test="`category-${category}`"
      @click="pick(category)"
      @keydown.right.prevent="step(1, $event)"
      @keydown.down.prevent="step(1, $event)"
      @keydown.left.prevent="step(-1, $event)"
      @keydown.up.prevent="step(-1, $event)"
    >
      <span
        class="grid size-14 place-items-center rounded-full transition-shadow duration-(--dur-ui)"
        :class="category === chosen ? 'shadow-[0_0_0_3px_var(--card),0_0_0_5px_var(--color-brand)]' : ''"
        :style="
          category === chosen
            ? { background: lookOf(category).swatch, color: lookOf(category).onSwatch }
            : { background: lookOf(category).tint, color: lookOf(category).ink }
        "
        aria-hidden="true"
      >
        <component :is="lookOf(category).icon" class="size-[22px]" />
      </span>
      <span class="w-full truncate text-center">{{ category }}</span>
    </button>
  </div>
</template>
