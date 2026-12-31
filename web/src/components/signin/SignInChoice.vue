<script setup lang="ts">
// The first sign-in screen while web sign-up is on (D94): sign in, or create an account.
// The page used to open on a form that signed up any new address, so a person with an
// account made a second one by mistake. Now both ways are plain to see and nothing is
// chosen for them: the two buttons are drawn from one list, so they can't drift apart in
// look or size. SignIn shows the way that was picked (SignInWays). The foot (the agreement,
// "What is Yosan?") comes from WelcomeLayout, as on every screen before Yosan's pages.
// Above the buttons, WhatYosanIs says in a few lines what Yosan is, for someone new, and
// SignUpPrice the price (D160); below
// them, while Yosan has a WhatsApp number, "Chat on WhatsApp" signs them up in the chat.
// The words can take another line when the fonts arrive, so the buttons keep their room but
// show only then (bug 301), or after 3 seconds without the fonts.
import { LogIn, UserPlus } from 'lucide-vue-next'
import { useFontsArrived } from '@/lib/fontsArrived'
import type { SignInWay } from '@/lib/signInWay'
import ChatOnWhatsApp from './ChatOnWhatsApp.vue'
import SignUpPrice from './SignUpPrice.vue'
import WelcomeLayout from './WelcomeLayout.vue'
import WhatYosanIs from './WhatYosanIs.vue'

type ChosenWay = Exclude<SignInWay, 'choose'>

defineProps<{ whatsappGreeting: string | null }>() // null: Yosan has no WhatsApp number
const emit = defineEmits<{ choose: [way: ChosenWay] }>()

const haveFontsArrived = useFontsArrived()

const OPTIONS = [
  { way: 'sign-in', label: 'email.way.signIn', icon: LogIn },
  { way: 'sign-up', label: 'email.way.create', icon: UserPlus },
] as const satisfies readonly { way: ChosenWay; label: string; icon: typeof LogIn }[]
</script>

<template>
  <WelcomeLayout :kicker="$t('email.way.chooseKicker')" :head="$t('email.way.chooseHead')">
    <div class="flex flex-col gap-2">
      <WhatYosanIs :has-whatsapp="whatsappGreeting !== null" />
      <SignUpPrice is-short />
    </div>
    <div class="flex flex-col gap-3.5" :class="{ invisible: !haveFontsArrived }" data-test="sign-in-choice">
      <button
        v-for="option in OPTIONS"
        :key="option.way"
        type="button"
        class="btn btn-primary"
        :data-test="`choose-${option.way}`"
        @click="emit('choose', option.way)"
      >
        <component :is="option.icon" class="size-5" aria-hidden="true" />{{ $t(option.label) }}
      </button>
      <ChatOnWhatsApp v-if="whatsappGreeting" :link="whatsappGreeting" />
    </div>
  </WelcomeLayout>
</template>
