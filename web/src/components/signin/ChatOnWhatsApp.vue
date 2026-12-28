<script setup lang="ts">
// "Chat on WhatsApp" for someone new, on the sign-in page's first screen and the public About:
// it opens Yosan's chat with a greeting typed in (lib/whatsapp.ts: useWhatsAppLinks), where
// they can sign up in the chat itself (D89), with no number to save. The parent shows it only
// while Yosan has a WhatsApp number. It only opens a chat the person starts: Yosan still never
// writes first (W1). A plain https link in a new tab, no window.open or intent:// tricks, so
// Telegram's in-app browser and Samsung Internet hand it to WhatsApp, and with no WhatsApp
// installed wa.me shows its own page. A short screen drops the full note to keep the page's fit.
// `hasSteps`: the sign-in page's version, a folded "New to Yosan? How to start" with the steps
// of signing up in the chat (src/whatsapp/newcomer_guide.py), in place of the note. One line
// while shut, so that page still fits (bug 162); a short desktop, 800x600, has no room for it.
import { MessageCircle } from 'lucide-vue-next'
import { computed, ref, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import FoldToggle from '../ui/FoldToggle.vue'
import StepList from '../ui/StepList.vue'

defineProps<{ link: string; hasSteps?: boolean }>()
const { t } = useI18n()
const areStepsOpen = ref(false)
const stepsId = useId()
const steps = computed(() => [
  { title: t('whatsapp.chat.steps.open', { button: t('whatsapp.chat.button') }) },
  { title: t('whatsapp.chat.steps.send') },
  { title: t('whatsapp.chat.steps.agree') },
])
</script>

<template>
  <div class="flex min-w-0 flex-col gap-1.5" data-test="chat-on-whatsapp">
    <a :href="link" target="_blank" rel="noopener noreferrer" class="btn btn-quiet no-underline" data-test="chat-link">
      <MessageCircle class="size-5" aria-hidden="true" />{{ $t('whatsapp.chat.button') }}
    </a>
    <div v-if="hasSteps" class="flex flex-col gap-3 short:md:hidden">
      <FoldToggle
        v-model="areStepsOpen"
        :label="$t('whatsapp.chat.howToStart')"
        :controls="stepsId"
        data-test="whatsapp-help"
      />
      <StepList v-show="areStepsOpen" :id="stepsId" :steps="steps" quiet data-test="whatsapp-steps" />
    </div>
    <span v-else class="text-sm leading-normal text-pretty text-muted short:hidden">{{
      $t('whatsapp.chat.note')
    }}</span>
  </div>
</template>
