<script setup lang="ts">
// /about for anyone without Yosan's pages: signed out, waiting for approval, or Yosan out
// of reach. The sign-in code email links here ("What is Yosan?"), so it sits in the sign-in
// screens' frame (WelcomeLayout: the headline, the chips and the terms link, the demo chat)
// and says what Yosan is, how an entry gets saved, and the way in. People with Yosan's pages
// get AboutPage inside the app instead (App.vue chooses).
import { ArrowRight } from 'lucide-vue-next'
import StepList from '@/components/ui/StepList.vue'
import WelcomeLayout from '@/components/signin/WelcomeLayout.vue'
import { useAboutSteps } from '@/lib/about'

// isSignedIn: they're signed in but have no pages yet, so the button opens Yosan rather
// than offering to sign in.
defineProps<{ isSignedIn: boolean }>()

const steps = useAboutSteps()
</script>

<template>
  <WelcomeLayout
    :kicker="$t('about.public.question')"
    :head="$t('about.public.head')"
    compact
    hides-about-link
    data-test="public-about"
  >
    <p class="m-0 text-base leading-normal text-pretty">{{ $t('about.public.intro') }}</p>
    <StepList :steps="steps" />
    <RouterLink to="/" class="btn btn-primary no-underline" data-test="about-way-in">
      {{ isSignedIn ? $t('agreement.openAva') : $t('about.public.signIn') }}
      <ArrowRight class="size-[18px]" aria-hidden="true" />
    </RouterLink>
  </WelcomeLayout>
</template>
