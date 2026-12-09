<script setup lang="ts">
// The agreement before Ava's pages (D35): the full text on a card, "Saya setuju" and
// "Tidak setuju". A newcomer's acceptance registers them; until then nothing is kept.
// Declining as a newcomer signs out, so the cookie, all there was, goes too; someone
// already in Ava keeps their data and can read the text again or delete it.
import { Check } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/lib/api'
import { acceptAgreement, useAgreement } from '@/lib/agreement'
import { signOut } from '@/lib/session'
import BusyLabel from '@/components/BusyLabel.vue'
import DeleteMyData from '@/components/account/DeleteMyData.vue'
import GateNote from '@/components/signin/GateNote.vue'
import WelcomeLayout from '@/components/signin/WelcomeLayout.vue'
import AgreementText from './AgreementText.vue'

const CHANGED = 409 // Ava's answer when the agreement changed after it was shown

const props = defineProps<{ isNewcomer: boolean }>()
const emit = defineEmits<{ done: [] }>()
const { t, te } = useI18n()
const { agreement, problem, load } = useAgreement()
const note = ref('')
// What this version changed, for someone already in Yosan; none for a version without a note.
const changeNote = computed(() => {
  const key = `agreement.changes.v${agreement.value?.version ?? ''}`
  return !props.isNewcomer && te(key) ? t(key) : ''
})
const isAccepting = ref(false)
const hasDeclined = ref(false)

async function accept(): Promise<void> {
  if (!agreement.value) return
  isAccepting.value = true
  try {
    await acceptAgreement(agreement.value.version)
    emit('done')
  } catch (error) {
    if (!(error instanceof ApiError && error.status === CHANGED)) throw error
    note.value = t('agreement.changed')
    await load()
  } finally {
    isAccepting.value = false
  }
}

async function decline(): Promise<void> {
  if (props.isNewcomer) await signOut()
  hasDeclined.value = true
}

async function leave(): Promise<void> {
  await signOut()
  emit('done')
}
</script>

<template>
  <WelcomeLayout :kicker="$t('agreement.kicker')" :head="$t('agreement.head')">
    <template v-if="hasDeclined">
      <GateNote kind="declined" :text="$t(isNewcomer ? 'agreement.declinedNewcomer' : 'agreement.declinedUser')" />
      <button v-if="isNewcomer" class="btn btn-primary w-fit" @click="emit('done')">
        {{ $t('agreement.backToSignIn') }}
      </button>
      <template v-else>
        <div class="flex flex-wrap gap-2">
          <button class="btn btn-primary" @click="hasDeclined = false">{{ $t('agreement.readAgain') }}</button>
          <button class="btn btn-quiet" @click="leave">{{ $t('agreement.signOut') }}</button>
        </div>
        <DeleteMyData />
      </template>
    </template>
    <GateNote v-else-if="problem" kind="unreachable" :text="problem" />
    <p v-else-if="!agreement" class="m-0 text-lg text-muted italic" role="status">{{ $t('agreement.loading') }}</p>
    <template v-else>
      <p class="m-0 text-[17px] leading-normal">
        {{ $t(isNewcomer ? 'agreement.intro' : 'agreement.renewed') }}
      </p>
      <p v-if="changeNote" class="m-0 text-[15px] leading-normal font-semibold" data-test="agreement-change">
        {{ changeNote }}
      </p>
      <p v-if="note" class="m-0 text-[15px] text-plum-ink" role="status">{{ note }}</p>
      <article
        class="max-h-[46dvh] overflow-y-auto rounded-xl bg-card p-5 shadow-[0_6px_20px_rgb(6_24_32/0.08)]"
        tabindex="0"
        :aria-label="$t('agreement.head')"
        data-test="agreement-text"
      >
        <AgreementText :text="agreement.text" />
      </article>
      <span class="kicker">{{ $t('agreement.version', { version: agreement.version }) }}</span>
      <div class="flex flex-wrap gap-2">
        <button class="btn btn-primary" :disabled="isAccepting" data-test="accept" @click="accept">
          <BusyLabel :busy="isAccepting" :label="$t('agreement.accept')" :busy-label="$t('agreement.accepting')">
            <Check class="size-4" aria-hidden="true" />
          </BusyLabel>
        </button>
        <button class="btn btn-quiet" :disabled="isAccepting" data-test="decline" @click="decline">
          {{ $t('agreement.decline') }}
        </button>
      </div>
    </template>
  </WelcomeLayout>
</template>
