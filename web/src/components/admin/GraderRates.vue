<script setup lang="ts">
// Each grader's pass rate over the window, as a bar, with the AI judge's average score, in
// a card (board DesktopAdmin: "Penilai"): teal when every answer passed, gold when some failed.
import { useI18n } from 'vue-i18n'
import type { GraderRate } from '@/lib/activity'

defineProps<{ rates: GraderRate[] }>()
const { te, t } = useI18n()

function name(grader: string): string {
  return te(`activity.graders.${grader}`) ? t(`activity.graders.${grader}`) : grader
}
</script>

<template>
  <section class="card flex flex-col gap-3.5 rounded-[22px] px-6 py-[22px] text-sm">
    <h2 class="m-0 mb-0.5 text-[22px]">{{ $t('activity.gradersTitle') }}</h2>
    <div v-for="rate in rates" :key="rate.grader" class="flex flex-col gap-1.5" data-test="grader-rate">
      <span class="flex justify-between gap-3">
        <span class="font-semibold">{{ name(rate.grader) }}</span>
        <span class="text-muted"
          >{{ $t('activity.graderNote', { passed: rate.passed, graded: rate.graded }) }}
          <template v-if="rate.average_score !== null">
            · {{ $t('activity.averageScore', { score: rate.average_score }) }}</template
          ></span
        >
      </span>
      <span class="h-2 rounded-xl bg-sunk">
        <span
          class="block h-2 rounded-xl"
          :class="rate.passed === rate.graded ? 'bg-(--color-teal)' : 'bg-gold'"
          :style="{ width: `${rate.graded ? (rate.passed / rate.graded) * 100 : 0}%` }"
        />
      </span>
    </div>
  </section>
</template>
