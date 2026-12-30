<script setup lang="ts">
// /about for anyone without Yosan's pages: signed out, waiting for approval, or Yosan out
// of reach. The sign-in code email links here ("What is Yosan?"), so it sits in the sign-in
// screens' frame (WelcomeLayout: the headline, the chips and the terms link, the demo chat)
// and says what Yosan is, how an entry gets saved, what it costs (D160), and the way in. People with Yosan's pages
// get AboutPage inside the app instead (App.vue chooses). While Yosan has a WhatsApp number,
// someone signed out may also start in WhatsApp ("Chat on WhatsApp"). Not someone signed in
// and waiting, nor AboutPage's people: a WhatsApp no account knows would open a second
// account in the chat, so they connect theirs with a code from Account instead.
import { ArrowRight } from 'lucide-vue-next'
import { computed } from 'vue'
import ChatOnWhatsApp from '@/components/signin/ChatOnWhatsApp.vue'
import SignUpPrice from '@/components/signin/SignUpPrice.vue'
import StepList from '@/components/ui/StepList.vue'
import WelcomeLayout from '@/components/signin/WelcomeLayout.vue'
import { useAboutSteps } from '@/lib/about'
import { chatNames, useWhatsAppLinks } from '@/lib/whatsapp'

// signedIn: true when they're signed in but have no pages yet, so the button opens Yosan
// rather than offering to sign in; null when it isn't known (Yosan couldn't be reached).
// Chat on WhatsApp waits for a known false: an unknown visitor may be signed in (bug hunt 112).
defineProps<{ signedIn: boolean | null }>()

const { greeting: whatsappGreeting } = useWhatsAppLinks()
const chats = computed(() => chatNames(whatsappGreeting.value !== null))
const steps = useAboutSteps(chats)
</script>

<template>
  <WelcomeLayout
    :kicker="$t('about.public.question')"
    :head="$t('about.public.head')"
    compact
    hides-about-link
    data-test="public-about"
  >
    <p class="m-0 text-base leading-normal text-pretty">{{ $t('about.public.intro', { chats }) }}</p>
    <StepList :steps="steps" />
    <SignUpPrice />
    <RouterLink to="/" class="btn btn-primary no-underline" data-test="about-way-in">
      {{ signedIn ? $t('agreement.openAva') : $t('about.public.signIn') }}
      <ArrowRight class="size-[18px]" aria-hidden="true" />
    </RouterLink>
    <ChatOnWhatsApp v-if="whatsappGreeting && signedIn === false" :link="whatsappGreeting" />
  </WelcomeLayout>
</template>
