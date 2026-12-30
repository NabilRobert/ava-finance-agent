<script setup lang="ts">
// The price, said before anyone signs up (D160): the free month, then what a month costs, and
// what happens if it isn't paid. It sits wherever an account can begin: the choice, Create an
// account, the no-account screen and the public About. `isShort` keeps the price alone, for the
// first choice, which has no room for more on a phone; the next screen says the rest. The numbers are Ava's (GET /api/me:
// offer, null while plans are off, and then nothing shows).
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatMoney } from '@/lib/money'
import { session } from '@/lib/session'

defineProps<{ isShort?: boolean }>()
const { t } = useI18n()
const words = computed(() => {
  const offer = session.me?.offer
  if (!offer) return null
  const { price_minor, currency, extra_days, frozen_days } = offer
  return {
    price: t('signin.price', { price: formatMoney(price_minor, currency) }),
    ifUnpaid: t('signin.priceIfUnpaid', { extraDays: extra_days, frozenDays: frozen_days }),
  }
})
</script>

<template>
  <p v-if="words" class="m-0 text-sm leading-normal text-pretty text-muted" data-test="sign-up-price">
    <b class="text-ink">{{ words.price }}</b
    >{{ isShort ? '' : ` ${words.ifUnpaid}` }}
  </p>
</template>
