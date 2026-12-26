<script setup lang="ts">
// /terms (D35; board Terms): the agreement for anyone, signed in or not. The bot's summary
// links here, and so does Account. A brand header with the wordmark and the language; on a
// desktop a table of contents (each part and its sections, then the version) beside the
// text. Shown in the interface language; Indonesian is the binding text, as each translation
// says itself (the page adds no note of its own).
import { ArrowLeft } from 'lucide-vue-next'
import { computed } from 'vue'
import { outlineOf, useAgreement } from '@/lib/agreement'
import AvaWordmark from '@/components/brand/AvaWordmark.vue'
import GateNote from '@/components/signin/GateNote.vue'
import AgreementText from '@/components/agreement/AgreementText.vue'
import LangSwitch from '@/layout/LangSwitch.vue'

const { agreement, problem } = useAgreement()
const outline = computed(() => (agreement.value ? outlineOf(agreement.value.text) : []))
</script>

<template>
  <div class="min-h-dvh">
    <header class="flex items-center justify-between bg-pattern-brand px-5 py-4 text-on-brand md:px-14 md:py-[18px]">
      <RouterLink to="/" class="text-on-brand no-underline"><AvaWordmark size="lg" /></RouterLink>
      <LangSwitch on-brand />
    </header>
    <main
      class="mx-auto grid grid-cols-1 max-w-[1100px] items-start gap-6 px-5 py-8 md:px-12 md:pt-10 md:pb-16 lg:grid-cols-[260px_minmax(0,1fr)] lg:gap-10"
    >
      <nav class="flex flex-col gap-3.5 lg:sticky lg:top-6" :aria-label="$t('agreement.termsLink')">
        <RouterLink to="/" class="flex w-fit items-center gap-2 text-[15px] font-semibold text-ink no-underline">
          <ArrowLeft class="size-4" aria-hidden="true" />{{ $t('agreement.openAva') }}
        </RouterLink>
        <div v-if="outline.length" class="card flex flex-col rounded-[20px] px-2 py-3.5 max-lg:hidden">
          <span class="kicker px-3 pb-2">{{ $t('agreement.termsLink') }}</span>
          <template v-for="part in outline" :key="part.id">
            <a
              :href="`#${part.id}`"
              class="rounded-xl px-3 py-2 text-[15px] font-bold text-ink no-underline hover:bg-sunk"
              >{{ part.text }}</a
            >
            <a
              v-for="section in part.sections"
              :key="section.id"
              :href="`#${section.id}`"
              class="rounded-lg py-1 pr-3 pl-6 text-sm text-muted no-underline hover:text-ink"
              >{{ section.text }}</a
            >
          </template>
        </div>
        <span v-if="agreement" class="px-3 text-[13px] text-muted max-lg:hidden">{{
          $t('agreement.version', { version: agreement.version })
        }}</span>
      </nav>
      <GateNote v-if="problem" kind="unreachable" :text="problem" />
      <p v-else-if="!agreement" class="m-0 text-lg text-muted italic" role="status">{{ $t('agreement.loading') }}</p>
      <article v-else class="card max-w-[760px] rounded-3xl px-5 py-7 md:px-[52px] md:py-11">
        <AgreementText :text="agreement.text" />
      </article>
    </main>
  </div>
</template>
