<script setup lang="ts">
// The foot of every screen before Yosan's pages (WelcomeLayout): who made it, with a link
// to their site, the agreement's link (D35) and "What is Yosan?", which opens the public
// About (PublicAboutPage), the page the sign-in email links to. The desktop's chips carry
// the agreement and privacy, except under 960px tall (`mid`), where the chips go and the
// link comes here: the two must use the same variant, or some height has no link (bug 103). A phone's foot stays two lines (bug 96: a third pushed the sign-in page into
// a scroll in id and ja): "What is Yosan?" takes the privacy line's place there, and the
// privacy line shows only on screens without it (mid-step and the About page itself),
// never on a short phone. The support email is a third line there, so on a `mid` screen the
// foot gives up its padding and, on a phone, some of the gap above it (WelcomeLayout):
// without that the sign-in page scrolled by up to 20px.
import { Lock } from 'lucide-vue-next'
import { MAKER } from '@/lib/maker'
import HelpContact from '../ui/HelpContact.vue'

// hidesAboutLink: this is the About page itself, so a link to it would go nowhere, or a
// step is under way that leaving would lose (bug 95).
// supportEmail: whom someone who can't get in writes to; nothing shows without one.
defineProps<{ hidesAboutLink?: boolean; supportEmail?: string | null }>()
</script>

<template>
  <footer
    class="mt-auto flex shrink-0 flex-wrap items-center gap-x-1.5 gap-y-1 pt-3 text-[13px] text-muted"
    :class="{ 'mid:gap-y-0.5 mid:pt-0': supportEmail }"
  >
    <span v-if="hidesAboutLink" class="flex items-center gap-1.5 short:hidden md:hidden" data-test="foot-privacy"
      ><Lock class="size-3.5" aria-hidden="true" />{{ $t('signin.onlyYouLong') }}<span aria-hidden="true">·</span></span
    >
    <span class="flex items-center gap-1.5 md:hidden mid:md:flex" data-test="foot-terms"
      ><RouterLink to="/terms" class="font-semibold">{{ $t('agreement.termsLink') }}</RouterLink
      ><span aria-hidden="true">·</span></span
    >
    <span v-if="!hidesAboutLink" class="flex items-center gap-1.5"
      ><RouterLink to="/about" class="font-semibold" data-test="about-link">{{
        $t('about.public.question')
      }}</RouterLink
      ><span aria-hidden="true">·</span></span
    >
    <i18n-t keypath="signin.madeBy" tag="span" scope="global" data-test="made-by">
      <template #name
        ><a :href="MAKER.url" target="_blank" rel="noopener noreferrer" class="font-semibold">{{
          MAKER.name
        }}</a></template
      >
    </i18n-t>
    <HelpContact :email="supportEmail" />
  </footer>
</template>
