<script setup lang="ts">
// "Batalkan pendaftaran" under an open request (D135): asked first (ConfirmBox), as someone who
// has already transferred should send the proof instead. Ava keeps the cancelled request's
// record; the page then shows the sign-up again.
import { ref } from 'vue'
import ConfirmBox from '../ui/ConfirmBox.vue'
import ProblemNote from '../ui/ProblemNote.vue'

defineProps<{ busy: boolean; problem: string }>()
const emit = defineEmits<{ cancel: [] }>()
const isAsking = ref(false)

function confirmed(): void {
  isAsking.value = false
  emit('cancel')
}
</script>

<template>
  <div class="flex flex-col gap-2.5 border-t border-line pt-3.5">
    <ProblemNote v-if="problem" :text="problem" />
    <ConfirmBox
      v-if="isAsking"
      :message="$t('plan.cancel.confirm')"
      :confirm-label="$t('plan.cancel.yes')"
      :busy="busy"
      @confirm="confirmed"
      @cancel="isAsking = false"
    />
    <button
      v-else
      type="button"
      class="w-fit text-sm font-semibold text-muted underline"
      :disabled="busy"
      data-test="plan-cancel"
      @click="isAsking = true"
    >
      {{ $t('plan.cancel.button') }}
    </button>
  </div>
</template>
