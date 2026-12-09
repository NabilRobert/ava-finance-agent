<script setup lang="ts">
// Where the person is on the way in (boards Setup, SetupSuccess): Masuk, Ketentuan, then Atur
// Yosan, the steps done checked in gold and joined by gold lines. The current step is numbered
// in the light ink with a soft ring; once setup is saved (isDone) it pops in teal and its check
// is drawn. On the brand header on a phone; above the card on a desktop.
import { Check } from 'lucide-vue-next'

defineProps<{ isDone?: boolean }>()

const STEPS = ['setup.steps.signIn', 'setup.steps.terms', 'setup.steps.setup'] as const
</script>

<template>
  <ol
    class="m-0 flex list-none items-center gap-2 p-0 text-xs font-semibold max-md:text-on-brand-muted md:text-muted"
    :aria-label="$t('setup.steps.label')"
  >
    <template v-for="(step, index) in STEPS" :key="step">
      <li v-if="index" aria-hidden="true" class="h-0.5 flex-1 rounded-[1px] bg-gold" />
      <li v-if="index < STEPS.length - 1" class="flex items-center gap-1.5">
        <span class="grid size-[22px] place-items-center rounded-full bg-gold text-on-gold">
          <Check class="size-3.5" aria-hidden="true" />
        </span>
        {{ $t(step) }}
      </li>
      <li
        v-else-if="isDone"
        class="flex items-center gap-1.5 font-bold max-md:text-on-brand md:text-ink"
        data-test="setup-step-done"
      >
        <span
          class="ok-pop grid size-[22px] place-items-center rounded-full bg-(--color-teal) text-on-gold shadow-[0_0_0_3px_color-mix(in_srgb,var(--color-teal)_30%,transparent)]"
        >
          <Check class="ok-draw size-3.5" aria-hidden="true" />
        </span>
        {{ $t(step) }}
      </li>
      <li v-else aria-current="step" class="flex items-center gap-1.5 font-bold max-md:text-on-brand md:text-ink">
        <span
          class="grid size-[22px] place-items-center rounded-full bg-on-brand text-brand shadow-[0_0_0_3px_color-mix(in_srgb,var(--on-brand)_25%,transparent)] md:bg-brand md:text-on-brand"
          >{{ index + 1 }}</span
        >{{ $t(step) }}
      </li>
    </template>
  </ol>
</template>
