<script setup lang="ts">
// /terms (D35): the agreement for anyone, signed in or not. The bot's summary links here,
// and so does Account. Shown in the interface language; Indonesian is the binding text.
import { ArrowLeft } from 'lucide-vue-next'
import { onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { fetchAgreement, type Agreement } from '@/lib/agreement'
import AvaWordmark from '@/components/AvaWordmark.vue'
import GateNote from '@/components/signin/GateNote.vue'
import AgreementText from '@/components/agreement/AgreementText.vue'
import LangSwitch from '@/layout/LangSwitch.vue'

const { t, locale } = useI18n()
const agreement = ref<Agreement | null>(null)
const problem = ref('')

async function load(): Promise<void> {
  try {
    agreement.value = await fetchAgreement(locale.value)
    problem.value = ''
  } catch {
    problem.value = t('agreement.unavailable')
  }
}

onMounted(load)
watch(locale, load)
</script>

<template>
  <div class="min-h-dvh bg-page">
    <header class="flex items-center justify-between bg-brand px-6 py-4 text-white md:px-14">
      <AvaWordmark size="hero" />
      <LangSwitch />
    </header>
    <main class="mx-auto flex max-w-[680px] flex-col gap-6 px-6 py-10 md:py-14">
      <RouterLink to="/" class="flex w-fit items-center gap-2 text-[15px] text-plum-ink hover:underline">
        <ArrowLeft class="size-4" aria-hidden="true" />{{ $t('agreement.openAva') }}
      </RouterLink>
      <GateNote v-if="problem" kind="unreachable" :text="problem" />
      <p v-else-if="!agreement" class="m-0 text-lg text-muted italic" role="status">{{ $t('agreement.loading') }}</p>
      <article v-else class="rounded-xs bg-card p-6 shadow-[0_6px_20px_rgb(6_24_32/0.08)] md:p-10">
        <AgreementText :text="agreement.text" />
      </article>
    </main>
  </div>
</template>
