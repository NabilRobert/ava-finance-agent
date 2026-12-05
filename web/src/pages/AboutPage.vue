<script setup lang="ts">
// About Ava: what it is, how an entry gets saved, Ava's three promises, and who made it.
import { FileLock2, ListChecks, ShieldCheck } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import StepList from '@/components/StepList.vue'

const MAKER = 'Nabil Robert'

const { t } = useI18n()
const steps = computed(() =>
  (['write', 'draft', 'save'] as const).map((step) => ({
    title: t(`about.steps.${step}`),
    note: t(`about.steps.${step}Note`),
  })),
)
const promises = computed(() => [
  { icon: FileLock2, title: t('about.promise.photos'), note: t('about.promise.photosNote') },
  { icon: ListChecks, title: t('about.promise.sources'), note: t('about.promise.sourcesNote') },
  { icon: ShieldCheck, title: t('about.promise.yours'), note: t('about.promise.yoursNote') },
])
</script>

<template>
  <div class="flex flex-col gap-7">
    <div class="grid items-start gap-8 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] lg:gap-12">
      <p class="m-0 text-[24px] leading-snug tracking-[-0.01em] text-pretty md:text-[30px]">{{ $t('about.lead') }}</p>
      <section class="flex flex-col gap-3.5">
        <span class="kicker">{{ $t('about.how') }}</span>
        <StepList :steps="steps" />
      </section>
    </div>
    <section class="flex flex-col gap-3.5">
      <span class="kicker">{{ $t('about.promises') }}</span>
      <div class="grid gap-7 md:grid-cols-3">
        <div v-for="promise in promises" :key="promise.title" class="flex flex-col gap-2 border-t-2 border-ink pt-3.5">
          <component :is="promise.icon" class="size-6 text-brand-ink" aria-hidden="true" />
          <span class="text-lg leading-tight font-semibold">{{ promise.title }}</span>
          <span class="text-[15px] leading-normal text-muted">{{ promise.note }}</span>
        </div>
      </div>
    </section>
    <section class="flex items-center gap-3.5 rounded-xs border border-line bg-card px-6 py-[22px]">
      <span class="grid size-14 shrink-0 place-items-center rounded-full bg-plum text-xl font-semibold text-white"
        >NR</span
      >
      <span class="flex flex-col">
        <span class="kicker">{{ $t('about.madeBy') }}</span>
        <span class="text-2xl font-semibold">{{ MAKER }}</span>
        <span class="text-sm text-muted">{{ $t('about.maker') }}</span>
      </span>
    </section>
    <span class="text-sm text-muted">{{ $t('about.version') }}</span>
  </div>
</template>
