<script setup lang="ts">
// The first setup, saved (board SetupSuccess): each answer checked off in a card, "Buka Yosan"
// to go in, then the three first steps, each going in at its page. Shown by SetupScreen in
// place of the form; the step indicator and the burst on the title live there too.
import { ArrowRight, Check, ChevronRight } from 'lucide-vue-next'
import { computed } from 'vue'
import { firstSteps } from '@/lib/firstSteps'

export interface SetupAnswer {
  label: string
  value: string
}

defineProps<{ answers: SetupAnswer[] }>()
const emit = defineEmits<{ open: [] }>()

// Each step's number on its own tint, as on the board: gold, then teal, then blue.
const STEP_TINTS = ['gold', 'teal', 'blue'] as const
const steps = computed(() => firstSteps())
</script>

<template>
  <p class="m-0 text-sm leading-normal text-muted">{{ $t('setup.doneNote') }}</p>
  <ul class="ok-rise card m-0 flex list-none flex-col rounded-[22px] px-4 py-1" data-test="setup-done">
    <li
      v-for="answer in answers"
      :key="answer.label"
      class="flex items-center gap-3 border-b border-line py-3 last:border-b-0"
    >
      <span
        class="grid size-7 shrink-0 place-items-center rounded-full bg-(--cat-teal-tint) text-(--cat-teal-ink)"
        aria-hidden="true"
        ><Check class="ok-draw size-3.5"
      /></span>
      <span class="flex-1 text-[15px] font-semibold">{{ answer.label }}</span>
      <span class="text-[15px] font-bold text-brand-ink">{{ answer.value }}</span>
    </li>
  </ul>
  <button type="button" class="btn btn-primary mt-1" data-test="setup-open" @click="emit('open')">
    {{ $t('setup.open') }}<ArrowRight class="size-[18px]" aria-hidden="true" />
  </button>
  <section class="mt-2.5 flex flex-col">
    <h2 class="kicker m-0">{{ $t('home.startHere') }}</h2>
    <ol class="m-0 list-none p-0">
      <li v-for="(step, index) in steps" :key="step.title" class="border-b border-line last:border-b-0">
        <RouterLink
          :to="step.to"
          class="flex items-center gap-3 py-2.5 text-ink no-underline"
          :data-test="`setup-step-${index + 1}`"
          @click="emit('open')"
        >
          <span
            class="grid size-[30px] shrink-0 place-items-center rounded-full text-[13px] font-bold"
            :style="{
              background: `var(--cat-${STEP_TINTS[index]}-tint)`,
              color: `var(--cat-${STEP_TINTS[index]}-ink)`,
            }"
            >{{ index + 1 }}</span
          >
          <span class="flex flex-1 flex-col">
            <span class="text-[15px] font-semibold">{{ step.title }}</span>
            <span v-if="step.to === '/ask'" class="text-[13px] text-muted">{{ step.example }}</span>
          </span>
          <ChevronRight class="size-4 text-muted" aria-hidden="true" />
        </RouterLink>
      </li>
    </ol>
  </section>
</template>
