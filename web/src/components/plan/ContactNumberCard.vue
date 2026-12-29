<script setup lang="ts">
// Paket's card for the number the operator may reach a payer on (D153). When a sign-up waits
// for it (`waitingFor`), it stands where Daftar was: saving goes on with that sign-up, which
// the card names, and a button leads back to the prices. Someone who paid or signed up before
// it was asked gets the same box, and nothing of theirs waits for it. With a number it shows
// it, Ubah at any time, and Hapus only while no paid plan needs it. A frozen person can't save
// one, so they only see it. The page reads Ava again on `changed`.
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/lib/api'
import { useBusyAction } from '@/lib/busyAction'
import { removeContactNumber } from '@/lib/contactNumber'
import { failureMessage } from '@/lib/failure'
import ConfirmBox from '../ui/ConfirmBox.vue'
import ProblemNote from '../ui/ProblemNote.vue'
import ContactNumberForm from './ContactNumberForm.vue'

const props = defineProps<{
  number: string | null // null: none given yet
  suggestion: string | null // WhatsApp's number to offer; null: none to offer
  canRemove: boolean
  waitingFor: string | null // the sign-up that goes on once it is saved; null: none waits
  isFrozen: boolean
}>()
const emit = defineEmits<{ changed: []; back: [] }>()
const isChanging = ref(false)
const isAsking = ref(false)
const { t } = useI18n()
const { isBusy, problem, run } = useBusyAction(removalFailure)
const isStep = computed(() => props.waitingFor !== null)
const backLabel = computed(() => {
  if (isStep.value) return t('plan.contactNumber.back')
  return props.number === null ? null : t('common.cancel')
})
const showsForm = computed(() => props.number === null || isChanging.value)

function left(): void {
  isChanging.value = false
  if (isStep.value) emit('back')
}

function saved(): void {
  isChanging.value = false
  emit('changed')
}

// Ava keeps it when a paid plan began in another tab or a chat since this page was read.
function removalFailure(error: unknown): string {
  const isStillPaying = error instanceof ApiError && error.reason === 'still_paying'
  return isStillPaying ? t('plan.contactNumber.keptWhilePaying') : failureMessage(error)
}

async function remove(): Promise<void> {
  const isRemoved = await run(removeContactNumber)
  isAsking.value = false
  if (isRemoved) emit('changed')
}
</script>

<template>
  <section
    class="card flex flex-col gap-3.5 rounded-3xl p-[18px] md:p-6"
    :data-test="isStep ? 'contact-number-step' : 'contact-number'"
  >
    <h2 class="m-0 text-xl">{{ $t(isStep ? 'plan.contactNumber.stepTitle' : 'plan.contactNumber.title') }}</h2>
    <p class="m-0 text-[15px]">{{ $t('plan.contactNumber.why') }}</p>
    <p v-if="waitingFor" class="m-0 text-[15px] font-semibold" data-test="contact-number-waiting">{{ waitingFor }}</p>
    <ContactNumberForm
      v-if="showsForm"
      :current="number"
      :suggestion="suggestion"
      :save-label="$t(isStep ? 'plan.contactNumber.saveAndGoOn' : 'plan.contactNumber.save')"
      :back-label="backLabel"
      :is-focused="isStep || isChanging"
      @saved="saved"
      @cancel="left"
    />
    <template v-else>
      <p class="plain-figure m-0 text-lg break-words" data-test="contact-number-shown">{{ number }}</p>
      <ProblemNote v-if="problem" :text="problem" />
      <ConfirmBox
        v-if="isAsking"
        :message="$t('plan.contactNumber.removeQuestion')"
        :confirm-label="$t('plan.contactNumber.removeYes')"
        :busy="isBusy"
        @confirm="remove"
        @cancel="isAsking = false"
      />
      <div v-else class="flex flex-wrap items-center gap-2.5">
        <button
          v-if="!isFrozen"
          type="button"
          class="btn btn-quiet"
          data-test="contact-number-change"
          @click="isChanging = true"
        >
          {{ $t('common.change') }}
        </button>
        <button
          v-if="canRemove"
          type="button"
          class="btn btn-quiet"
          data-test="contact-number-remove"
          @click="isAsking = true"
        >
          {{ $t('plan.contactNumber.remove') }}
        </button>
        <span v-else class="text-[12.5px] leading-[1.45] text-muted">{{
          $t('plan.contactNumber.keptWhilePaying')
        }}</span>
      </div>
    </template>
  </section>
</template>
