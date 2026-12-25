<script setup lang="ts">
// What the sign-in page says when there's no way in yet, the design's gate cards (board
// SignInUnreachable): a thank-you card while an account waits for approval, or once a code
// is reported (`reported`, D97), or a Sign in that found no account (`no-account`: calm, as
// nothing went wrong and Create an account is one tap away); an alert card that
// rises in, its icon settling with a ring, for an account Yosan isn't for or Yosan being out of
// reach (with "Coba lagi" when `canRetry`), or a sign-in link that can't be used any more
// (`gone`, board LinkGone); a quiet line for a used sign-in link, which sits inside the
// sign-in form.
import { Ban, CloudOff, Hourglass, Link2Off, RotateCw, ShieldCheck, UserX } from 'lucide-vue-next'

type Kind = 'waiting' | 'reported' | 'no-account' | 'link' | 'declined' | 'unreachable' | 'gone'
const ICONS = {
  waiting: Hourglass,
  reported: ShieldCheck,
  'no-account': UserX,
  link: Link2Off,
  declined: Ban,
  unreachable: CloudOff,
  gone: Link2Off,
}

defineProps<{ kind: Kind; text: string; title?: string; canRetry?: boolean }>()
defineEmits<{ retry: [] }>()
</script>

<template>
  <section
    v-if="kind === 'waiting' || kind === 'reported' || kind === 'no-account'"
    class="card flex gap-3.5 rounded-3xl p-6"
    role="status"
  >
    <span class="grid size-12 shrink-0 place-items-center rounded-full bg-(--cat-gold-tint) text-(--cat-gold-ink)">
      <component :is="ICONS[kind]" class="size-6" aria-hidden="true" />
    </span>
    <!-- min-w-0: a long word or an unbroken Japanese run would push the card past the screen -->
    <span class="flex min-w-0 flex-col gap-1.5 wraps-anywhere">
      <span v-if="title" class="text-xl font-bold">{{ title }}</span>
      <span class="text-base leading-normal">{{ text }}</span>
    </span>
  </section>
  <p v-else-if="kind === 'link'" class="m-0 flex gap-3 px-1 text-[15px] leading-snug text-muted" role="alert">
    <Link2Off class="mt-0.5 size-[18px] shrink-0" aria-hidden="true" />{{ text }}
  </p>
  <section v-else class="gt-card card flex flex-col items-start gap-4 rounded-3xl px-6 py-[26px]" role="alert">
    <span
      class="gt-ic relative grid size-14 place-items-center rounded-full bg-(--cat-pink-tint) text-(--cat-pink-ink)"
    >
      <component :is="ICONS[kind]" class="size-6" aria-hidden="true" />
    </span>
    <p class="m-0 text-lg leading-[1.4] font-semibold">{{ text }}</p>
    <button v-if="canRetry" type="button" class="yb-breathe btn btn-primary w-full" @click="$emit('retry')">
      <RotateCw class="size-[18px]" aria-hidden="true" />{{ $t('common.retry') }}
    </button>
  </section>
</template>
