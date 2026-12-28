<script setup lang="ts">
// Where the person is on the way in (boards Setup, SetupSuccess): Masuk, Ketentuan, Username
// (D144), then Atur Yosan, the steps done checked in gold and joined by gold lines. The current
// step (`at`) is numbered in the light ink with a soft ring; once setup is saved (isDone) it
// pops in teal and its check is drawn. A step still to come is numbered, faint. On the brand
// header on a phone, where a done step shows only its check; above the card on a desktop.
import { Check } from 'lucide-vue-next'
import { computed } from 'vue'

export type StepAt = 'username' | 'setup'

const props = withDefaults(defineProps<{ isDone?: boolean; at?: StepAt }>(), { at: 'setup' })

const STEPS = ['signIn', 'terms', 'username', 'setup'] as const
const current = computed(() => STEPS.indexOf(props.at))
</script>

<template>
  <ol
    class="m-0 flex list-none items-center gap-2 p-0 text-xs font-semibold max-md:text-on-brand-muted md:text-muted"
    :aria-label="$t('setup.steps.label')"
  >
    <template v-for="(step, index) in STEPS" :key="step">
      <li
        v-if="index"
        aria-hidden="true"
        class="h-0.5 flex-1 rounded-[1px]"
        :class="index <= current ? 'bg-gold' : 'bg-current opacity-30'"
      />
      <li v-if="index < current" class="flex items-center gap-1.5">
        <span class="grid size-[22px] place-items-center rounded-full bg-gold text-on-gold">
          <Check class="size-3.5" aria-hidden="true" />
        </span>
        <!-- four labels don't fit a 360px phone: a done step keeps its check, and its name is read out -->
        <span class="max-md:sr-only">{{ $t(`setup.steps.${step}`) }}</span>
      </li>
      <li v-else-if="index > current" class="flex items-center gap-1.5 opacity-70" data-test="setup-step-later">
        <span class="grid size-[22px] place-items-center rounded-full border border-current">{{ index + 1 }}</span>
        {{ $t(`setup.steps.${step}`) }}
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
        {{ $t(`setup.steps.${step}`) }}
      </li>
      <li v-else aria-current="step" class="flex items-center gap-1.5 font-bold max-md:text-on-brand md:text-ink">
        <span
          class="grid size-[22px] place-items-center rounded-full bg-on-brand text-brand shadow-[0_0_0_3px_color-mix(in_srgb,var(--on-brand)_25%,transparent)] md:bg-brand md:text-on-brand"
          >{{ index + 1 }}</span
        >{{ $t(`setup.steps.${step}`) }}
      </li>
    </template>
  </ol>
</template>
