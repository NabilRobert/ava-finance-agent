<script setup lang="ts">
// What Yosan is, in a few lines, on the first sign-in screen (SignInChoice), which looked
// empty with only its two buttons. No board draws it, so it uses the welcome card's own
// type and icons. Every claim is one the About page makes (about.ts): by chat on Telegram,
// the web, and WhatsApp while Yosan has a number there, answers from your own entries, and
// data you can delete at any time. A short phone and a phone turned sideways keep the lead
// line only, so the choice still fits with no scroll (a short desktop has room for the
// points); the foot's "What is Yosan?" link, under the card, has the rest.
import { ChartPie, MessageCircle, ShieldCheck } from 'lucide-vue-next'
import { computed } from 'vue'
import { chatNames } from '@/lib/whatsapp'

const props = defineProps<{ hasWhatsapp: boolean }>()
const chats = computed(() => chatNames(props.hasWhatsapp))

const POINTS = [
  { key: 'email.way.about.chat', icon: MessageCircle },
  { key: 'email.way.about.see', icon: ChartPie },
  { key: 'email.way.about.yours', icon: ShieldCheck },
] as const satisfies readonly { key: string; icon: typeof ChartPie }[]
</script>

<template>
  <div class="flex flex-col gap-2" data-test="what-yosan-is">
    <p class="m-0 text-[15px] leading-normal text-pretty text-muted">{{ $t('email.way.about.lead') }}</p>
    <ul
      class="m-0 flex list-none flex-col gap-1.5 p-0 text-[15px] short:max-md:hidden low:hidden"
      data-test="what-yosan-is-points"
    >
      <li v-for="point in POINTS" :key="point.key" class="flex items-start gap-2.5">
        <component :is="point.icon" class="mt-0.5 size-[18px] shrink-0 text-plum-ink" aria-hidden="true" />
        <span class="text-pretty">{{ $t(point.key, { chats }) }}</span>
      </li>
    </ul>
  </div>
</template>
