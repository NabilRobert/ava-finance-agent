<script setup lang="ts">
// The foot of every screen before Yosan's pages (WelcomeLayout): who made it, with a link
// to their site, and the agreement's link (D35), with the privacy line on a phone. The
// desktop's chips carry those two, except on a short screen, where the chips go and the
// link comes here; a short phone drops the privacy line, so the foot stays two short lines.
// "What is Yosan?" opens the public About (PublicAboutPage), the page the sign-in email
// links to, on every screen but that one.
import { Lock } from 'lucide-vue-next'
import { MAKER } from '@/lib/maker'

// hidesAboutLink: this is the About page itself, so a link to it would go nowhere.
defineProps<{ hidesAboutLink?: boolean }>()
</script>

<template>
  <footer class="mt-auto flex shrink-0 flex-wrap items-center gap-x-1.5 gap-y-1 pt-3 text-[13px] text-muted">
    <span class="flex items-center gap-1.5 short:hidden md:hidden"
      ><Lock class="size-3.5" aria-hidden="true" />{{ $t('signin.onlyYouLong') }}<span aria-hidden="true">·</span></span
    >
    <span class="flex items-center gap-1.5 md:hidden short:md:flex"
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
  </footer>
</template>
