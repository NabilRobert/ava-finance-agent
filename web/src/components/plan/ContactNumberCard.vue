<script setup lang="ts">
// Paket's card for the number the operator may reach a payer on (D153). Without one it is the
// step before Daftar, and asks (ContactNumberForm); someone who signed up before it was asked
// gets the same box beside their open request, and nothing of theirs waits for it. With one it
// shows the number, Ubah at any time, and Hapus only while no paid plan needs it. A frozen
// person can't save one, so they only see it. The page reads Ava again on `changed`.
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
  isStep: boolean // the sign-up waits for it
  isFrozen: boolean
}>()
const emit = defineEmits<{ changed: [] }>()
const isChanging = ref(false)
const isAsking = ref(false)
const { t } = useI18n()
const { isBusy, problem, run } = useBusyAction(removalFailure)
const showsForm = computed(() => props.number === null || isChanging.value)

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
    :data-test="isStep ? 'plan-step-needs_contact_number' : 'contact-number'"
  >
    <h2 class="m-0 text-xl">{{ $t(isStep ? 'plan.contactNumber.stepTitle' : 'plan.contactNumber.title') }}</h2>
    <p class="m-0 text-[15px]">{{ $t('plan.contactNumber.why') }}</p>
    <ContactNumberForm
      v-if="showsForm"
      :current="number"
      :suggestion="suggestion"
      @saved="saved"
      @cancel="isChanging = false"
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
