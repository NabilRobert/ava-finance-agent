<script setup lang="ts">
// "Jenis" (board AsetAdd): every kind as a chip with its round icon, two to a row; the
// chosen one on the brand colour. Arrow keys move the choice, as a radio group should.
import { HOLDING_KINDS, kindLook, type HoldingKind } from '@/lib/holdingKinds'
import { stepChoice } from '@/lib/radioGroup'
import FieldProblem from '@/components/FieldProblem.vue'

defineProps<{ label: string; problem?: string }>()
const kind = defineModel<HoldingKind | ''>({ required: true })

function step(offset: number, event: KeyboardEvent): void {
  const next = stepChoice<HoldingKind | ''>(HOLDING_KINDS, kind.value, offset, event)
  if (next) kind.value = next
}
</script>

<template>
  <div class="flex flex-col gap-1.5">
    <span class="field-label">{{ label }}</span>
    <div class="grid grid-cols-2 gap-1.5" role="radiogroup" :aria-label="label">
      <button
        v-for="(option, index) in HOLDING_KINDS"
        :key="option"
        type="button"
        role="radio"
        :aria-checked="kind === option"
        :tabindex="kind === option || (!kind && index === 0) ? 0 : -1"
        class="flex h-10 min-w-0 items-center gap-1.5 rounded-[13px] border pr-2 pl-1.5 text-left text-[13px]"
        :class="kind === option ? 'border-brand bg-brand font-bold text-on-brand' : 'border-line bg-card font-semibold'"
        :data-test="`kind-${option}`"
        @click="kind = option"
        @keydown.right.prevent="step(1, $event)"
        @keydown.down.prevent="step(1, $event)"
        @keydown.left.prevent="step(-1, $event)"
        @keydown.up.prevent="step(-1, $event)"
      >
        <span
          class="grid size-6 shrink-0 place-items-center rounded-full"
          :style="{ background: kindLook(option).tint, color: kindLook(option).ink }"
          aria-hidden="true"
        >
          <component :is="kindLook(option).icon" class="size-3.5" />
        </span>
        <span class="truncate">{{ $t(`assets.kinds.${option}`) }}</span>
      </button>
    </div>
    <FieldProblem v-if="problem" :text="problem" />
  </div>
</template>
