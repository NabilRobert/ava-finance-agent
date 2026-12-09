<script setup lang="ts">
// About Ava: what it is, how an entry gets saved, Ava's three promises, and who made it.
// On a phone: the kite with the title, a shorter lead, the promises as rows.
import { FileText, Lock, Trash2 } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AvaKite from '@/components/AvaKite.vue'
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
  { icon: Lock, title: t('about.promise.photos'), note: t('about.promise.photosNote') },
  { icon: FileText, title: t('about.promise.sources'), note: t('about.promise.sourcesNote') },
  { icon: Trash2, title: t('about.promise.yours'), note: t('about.promise.yoursNote') },
])
</script>

<template>
  <div class="flex flex-col gap-7">
    <h2 class="m-0 flex items-center gap-3 text-[28px] font-semibold text-brand-ink md:hidden">
      <AvaKite class="w-16" /><span class="text-ink">{{ $t('nav.about') }}</span>
    </h2>
    <div class="grid items-start gap-8 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] lg:gap-12">
      <i18n-t
        keypath="about.lead"
        tag="p"
        class="m-0 text-[30px] leading-snug tracking-[-0.01em] text-pretty max-md:hidden"
        scope="global"
      >
        <template #example><i>“kopi 35rb”</i></template>
      </i18n-t>
      <i18n-t
        keypath="about.leadShort"
        tag="p"
        class="m-0 text-[22px] leading-snug text-pretty md:hidden"
        scope="global"
      >
        <template #example><i>“kopi 35rb”</i></template>
      </i18n-t>
      <section class="flex flex-col gap-3.5 max-md:hidden">
        <span class="kicker">{{ $t('about.how') }}</span>
        <StepList :steps="steps" />
      </section>
    </div>
    <section class="flex flex-col gap-3.5">
      <span class="kicker">{{ $t('about.promises') }}</span>
      <div class="grid gap-4 md:grid-cols-3 md:gap-7">
        <div
          v-for="promise in promises"
          :key="promise.title"
          class="flex gap-3 max-md:border-t max-md:border-line max-md:pt-3.5 md:flex-col md:gap-2 md:border-t-2 md:border-ink md:pt-3.5"
        >
          <component :is="promise.icon" class="size-6 shrink-0 text-brand-ink" aria-hidden="true" />
          <span class="flex flex-col gap-1">
            <span class="text-lg leading-tight font-semibold">{{ promise.title }}</span>
            <span class="text-[15px] leading-normal text-muted">{{ promise.note }}</span>
          </span>
        </div>
      </div>
    </section>
    <section
      class="flex items-center gap-3.5 rounded-xl border border-line bg-card px-6 py-[22px] max-md:flex-col max-md:items-start"
    >
      <span
        class="grid size-14 shrink-0 place-items-center rounded-full bg-plum text-xl font-semibold text-on-accent italic"
        >NR</span
      >
      <span class="flex flex-col">
        <span class="kicker">{{ $t('about.madeBy') }}</span>
        <span class="text-2xl font-semibold">{{ MAKER }}</span>
        <span class="text-sm text-muted">{{ $t('about.maker') }}</span>
      </span>
    </section>
    <span class="text-sm text-muted"
      ><span class="md:hidden">{{ $t('about.versionShort') }}</span
      ><span class="max-md:hidden">{{ $t('about.version') }}</span></span
    >
  </div>
</template>
