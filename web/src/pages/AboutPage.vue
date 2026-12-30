<script setup lang="ts">
// About Yosan (board About): what it is on a brand card with the wordmark and the version,
// its three promises as a card of rows, and who made it. A desktop (no board) adds how an
// entry gets saved beside the card. Shown to people with Yosan's pages; anyone else who
// opens /about gets PublicAboutPage.
import { FileText, Lock, Trash2 } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AvaWordmark from '@/components/brand/AvaWordmark.vue'
import StepList from '@/components/ui/StepList.vue'
import { useAboutSteps } from '@/lib/about'
import { MAKER } from '@/lib/maker'
import { useChatNames, useWhatsAppLinks } from '@/lib/whatsapp'

const { t } = useI18n()
const { greeting: whatsappGreeting } = useWhatsAppLinks()
const steps = useAboutSteps(useChatNames(() => whatsappGreeting.value !== null))
// Each promise's icon on a category tint, as drawn: blue, gold, red.
const promises = computed(() => [
  {
    icon: Lock,
    tone: 'bg-(--cat-blue-tint) text-(--cat-blue-ink)',
    title: t('about.promise.photos'),
    note: t('about.promise.photosNote'),
  },
  {
    icon: FileText,
    tone: 'bg-(--cat-gold-tint) text-(--cat-gold-ink)',
    title: t('about.promise.sources'),
    note: t('about.promise.sourcesNote'),
  },
  {
    icon: Trash2,
    tone: 'bg-(--cat-red-tint) text-neg',
    title: t('about.promise.yours'),
    note: t('about.promise.yoursNote'),
  },
])
</script>

<template>
  <div class="flex flex-col gap-5 md:gap-7">
    <div class="grid grid-cols-1 items-start gap-5 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] lg:gap-12">
      <div
        class="flex flex-col gap-3.5 rounded-[28px] bg-pattern-brand px-5 pt-5 pb-[22px] text-on-brand md:gap-4 md:p-7"
      >
        <AvaWordmark size="lg" />
        <i18n-t
          keypath="about.leadShort"
          tag="p"
          class="m-0 text-xl leading-[1.4] font-semibold text-pretty md:hidden"
          scope="global"
        >
          <template #example
            ><i class="text-gold">{{ $t('common.quoted', { text: $t('common.exampleEntry') }) }}</i></template
          >
        </i18n-t>
        <i18n-t
          keypath="about.lead"
          tag="p"
          class="m-0 text-2xl leading-snug font-semibold text-pretty max-md:hidden"
          scope="global"
        >
          <template #example
            ><i class="text-gold">{{ $t('common.quoted', { text: $t('common.exampleEntry') }) }}</i></template
          >
        </i18n-t>
        <span class="w-fit rounded-[14px] bg-gold/18 px-3 py-[5px] text-[13px] font-semibold text-gold">{{
          $t('about.versionShort')
        }}</span>
      </div>
      <section class="flex flex-col gap-3.5 max-lg:hidden">
        <span class="kicker">{{ $t('about.how') }}</span>
        <StepList :steps="steps" />
      </section>
    </div>
    <section class="flex flex-col gap-2.5">
      <h2 class="kicker m-0">{{ $t('about.promises') }}</h2>
      <div class="card rounded-3xl px-4 py-1 md:grid md:grid-cols-3 md:gap-6 md:px-6 md:py-5">
        <div
          v-for="promise in promises"
          :key="promise.title"
          class="flex gap-3 border-b border-line py-3.5 last:border-b-0 md:flex-col md:border-0 md:py-0"
        >
          <span class="grid size-10 shrink-0 place-items-center rounded-full" :class="promise.tone">
            <component :is="promise.icon" class="size-5" aria-hidden="true" />
          </span>
          <span class="flex flex-col gap-0.5">
            <span class="text-[15px] font-bold">{{ promise.title }}</span>
            <span class="text-[13px] leading-[1.45] text-muted">{{ promise.note }}</span>
          </span>
        </div>
      </div>
    </section>
    <section class="card flex items-center gap-3.5 rounded-3xl p-4 md:w-fit md:pr-8">
      <span
        class="grid size-[52px] shrink-0 place-items-center rounded-full bg-plum text-lg font-bold text-on-accent italic"
        aria-hidden="true"
        >NR</span
      >
      <span class="flex flex-col gap-px">
        <span class="kicker">{{ $t('about.madeBy') }}</span>
        <span class="font-display text-xl">{{ MAKER.name }}</span>
        <span class="text-[13px] text-muted">{{ $t('about.maker') }}</span>
      </span>
    </section>
  </div>
</template>
