<script setup lang="ts">
// "Jenis" (board AsetAdd): every kind offered as a chip with its round icon, two to a row;
// the chosen one on the brand colour. Arrow keys move the choice, as a radio group should.
// The options are the side's fixed kinds, then the person's own (D61); given a list adapter,
// "+ Jenis baru" follows them and picks the kind it makes.
import { computed } from 'vue'
import type { KindOption } from '@/lib/customKinds'
import type { OwnListAdapter } from '@/lib/ownLists'
import { stepChoice } from '@/lib/radioGroup'
import QuickAddCategory from '@/components/categories/QuickAddCategory.vue'
import FieldProblem from '@/components/ui/FieldProblem.vue'

const props = defineProps<{
  label: string
  options: KindOption[]
  side: string // a new kind's side
  newKind?: OwnListAdapter
  problem?: string
}>()
const kind = defineModel<string>({ required: true })
const values = computed(() => props.options.map((option) => option.value))

function step(offset: number, event: KeyboardEvent): void {
  const next = stepChoice(values.value, kind.value, offset, event)
  if (next) kind.value = next
}
</script>

<template>
  <div class="flex flex-col gap-1.5">
    <span class="field-label">{{ label }}</span>
    <div class="grid grid-cols-2 gap-1.5" role="radiogroup" :aria-label="label">
      <button
        v-for="(option, index) in options"
        :key="option.value"
        type="button"
        role="radio"
        :aria-checked="kind === option.value"
        :tabindex="kind === option.value || (!kind && index === 0) ? 0 : -1"
        class="flex h-10 min-w-0 items-center gap-1.5 rounded-[13px] border pr-2 pl-1.5 text-left text-[13px]"
        :class="
          kind === option.value ? 'border-brand bg-brand font-bold text-on-brand' : 'border-line bg-card font-semibold'
        "
        :data-test="`kind-${option.value}`"
        @click="kind = option.value"
        @keydown.right.prevent="step(1, $event)"
        @keydown.down.prevent="step(1, $event)"
        @keydown.left.prevent="step(-1, $event)"
        @keydown.up.prevent="step(-1, $event)"
      >
        <span
          class="grid size-6 shrink-0 place-items-center rounded-full"
          :style="{ background: option.look.tint, color: option.look.ink }"
          aria-hidden="true"
        >
          <component :is="option.look.icon" class="size-3.5" />
        </span>
        <span class="truncate">{{ option.label }}</span>
      </button>
    </div>
    <QuickAddCategory v-if="newKind" :direction="side" :adapter="newKind" @added="kind = $event" />
    <FieldProblem v-if="problem" :text="problem" />
  </div>
</template>
