<script setup lang="ts">
// Home's "add your email" card (board Home email card; D82): only while email sign-in is
// on, for an account with no email yet, until this browser says "Later". It asks the
// server for the account's email only then, so nothing is fetched while email is off.
// "Add email" goes to Account, where the email row adds it.
import { Mail } from 'lucide-vue-next'
import { onMounted, ref } from 'vue'
import { signInWays } from '@/lib/emailSignin'
import { isEmailCardPutOff, putOffEmailCard } from '@/lib/preferences'

const props = defineProps<{ isEmailOn: boolean }>()
const isShown = ref(false)

onMounted(async () => {
  if (!props.isEmailOn || isEmailCardPutOff()) return
  try {
    isShown.value = (await signInWays()).email === null
  } catch {
    return // a card that can wait: no error for it on Home
  }
})

function later(): void {
  putOffEmailCard()
  isShown.value = false
}
</script>

<template>
  <section v-if="isShown" class="card flex flex-col gap-3 px-5 py-[18px] md:px-6" data-test="add-email-card">
    <span class="flex items-center gap-2.5 text-base font-bold">
      <Mail class="size-5 text-brand" aria-hidden="true" />{{ $t('email.homeCard.title') }}
    </span>
    <p class="m-0 text-[14px] leading-normal text-pretty text-muted">{{ $t('email.homeCard.body') }}</p>
    <div class="flex gap-2.5">
      <RouterLink to="/account" class="btn btn-primary h-10 rounded-[14px] text-[14px] no-underline">
        {{ $t('email.homeCard.add') }}
      </RouterLink>
      <button type="button" class="btn btn-quiet h-10 rounded-[14px] text-[14px]" @click="later">
        {{ $t('email.homeCard.later') }}
      </button>
    </div>
  </section>
</template>
