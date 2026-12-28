<script setup lang="ts">
// "Hapus datamu?" (board DeleteMyData): a sheet on a phone, a dialog on a desktop, that says
// what happens and when (today Yosan stops using the data; for 3 days it can be undone; after
// the date it is deleted), then "Hapus dataku" or Batal. Someone who paid for a plan also reads
// that the record of it stays, so the button waits for that answer. Nothing is asked of the browser.
import { Trash2 } from 'lucide-vue-next'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { keepsPaymentRecords, useDeletion } from '@/lib/deletion'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import OverlayPanel from '@/components/ui/OverlayPanel.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'

const emit = defineEmits<{ close: [] }>()
const { t } = useI18n()
const { deadlineText, isBusy, problem, schedule } = useDeletion()
// Each step's number colour: brand now, gold while it can be undone, red once it's done.
const steps = computed(() => [
  { title: t('account.deleteSteps.today'), note: t('account.deleteSteps.todayNote'), tone: 'bg-brand text-on-brand' },
  { title: t('account.deleteSteps.grace'), note: t('account.deleteSteps.graceNote'), tone: 'bg-gold text-on-gold' },
  {
    title: t('account.deleteSteps.after', { date: deadlineText.value }),
    note: t('account.deleteSteps.afterNote'),
    tone: 'bg-neg text-card',
  },
])

const isAsked = ref(false)
const keepsPayments = ref(false)
onMounted(async () => {
  keepsPayments.value = await keepsPaymentRecords()
  isAsked.value = true
})

async function confirm(): Promise<void> {
  if (await schedule()) emit('close')
}
</script>

<template>
  <OverlayPanel kind="dialog" :label="$t('account.confirmTitle')" @close="emit('close')">
    <div class="flex flex-col gap-3.5 px-[22px] pt-3 pb-7 md:p-7">
      <span class="h-[5px] w-11 self-center rounded-sm bg-(--other) md:hidden" aria-hidden="true" />
      <div class="mt-1 flex items-center gap-3">
        <span class="grid size-12 shrink-0 place-items-center rounded-full bg-(--cat-red-tint) text-neg">
          <Trash2 class="size-[22px]" aria-hidden="true" />
        </span>
        <span class="flex flex-col gap-0.5">
          <span class="kicker">{{ $t('account.privacy') }}</span>
          <h2 class="m-0 text-2xl">{{ $t('account.confirmTitle') }}</h2>
        </span>
      </div>
      <p class="m-0 text-[15px] leading-normal text-muted">{{ $t('account.confirmNote') }}</p>
      <ol class="m-0 flex list-none flex-col gap-3 rounded-[18px] bg-sunk px-4 py-3.5">
        <li v-for="(step, index) in steps" :key="step.title" class="flex items-start gap-3">
          <span class="grid size-7 shrink-0 place-items-center rounded-full text-[13px] font-bold" :class="step.tone">{{
            index + 1
          }}</span>
          <span class="flex flex-col">
            <span class="text-sm font-bold">{{ step.title }}</span>
            <span class="text-[13px] leading-[1.4] text-muted">{{ step.note }}</span>
          </span>
        </li>
      </ol>
      <p v-if="keepsPayments" class="m-0 text-sm leading-normal" data-test="payments-stay">
        {{ $t('account.paymentsStay') }}
      </p>
      <ProblemNote v-if="problem" :text="problem" />
      <div class="mt-1 flex flex-col gap-2.5">
        <button
          type="button"
          class="btn bg-neg font-bold text-card"
          :disabled="isBusy || !isAsked"
          :aria-busy="isBusy"
          data-test="confirm-delete"
          @click="confirm"
        >
          <Trash2 class="size-[18px]" aria-hidden="true" />
          <BusyLabel :busy="isBusy" :label="$t('account.confirmButton')" :busy-label="$t('edit.saving')" />
        </button>
        <button type="button" class="btn btn-quiet" @click="emit('close')">{{ $t('account.cancel') }}</button>
      </div>
    </div>
  </OverlayPanel>
</template>
