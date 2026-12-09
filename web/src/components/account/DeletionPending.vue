<script setup lang="ts">
// "Penghapusan dijadwalkan" (boards AccountDeletion, DesktopAccountDeletion): Yosan has stopped
// using the person's data and deletes it after the date; one big button undoes it. It rises
// in and its icon pulses gently. On a phone it is a card at the top of Account; `inset` is
// the desktop's version inside the privacy card.
import { Trash2, Undo2 } from 'lucide-vue-next'
import { useDeletion } from '@/lib/deletion'
import BusyLabel from '@/components/BusyLabel.vue'
import ProblemNote from '@/components/ProblemNote.vue'

defineProps<{ inset?: boolean }>()
const { deadlineText, isBusy, problem, undo } = useDeletion()
</script>

<template>
  <section
    class="yb-in flex flex-col gap-3"
    :class="
      inset ? 'rounded-[20px] border border-line bg-sunk p-5' : 'card rounded-3xl border-[1.5px] border-blush p-[18px]'
    "
    role="status"
    data-test="deletion-pending"
  >
    <div class="flex items-center gap-3">
      <span class="dc-breathe grid size-11 shrink-0 place-items-center rounded-full bg-(--cat-red-tint) text-neg">
        <Trash2 class="size-5" aria-hidden="true" />
      </span>
      <span class="flex flex-col gap-0.5">
        <span v-if="!inset" class="kicker">{{ $t('account.privacy') }}</span>
        <h2 class="m-0 text-xl" :class="inset ? 'md:text-[22px]' : ''">{{ $t('account.scheduledTitle') }}</h2>
      </span>
    </div>
    <p class="m-0 text-sm leading-normal md:text-[15px]">{{ $t('account.deleting', { date: deadlineText }) }}</p>
    <button
      type="button"
      class="btn btn-primary"
      :class="inset ? 'w-fit' : ''"
      :disabled="isBusy"
      :aria-busy="isBusy"
      data-test="undo-deletion"
      @click="undo"
    >
      <Undo2 class="size-[18px]" aria-hidden="true" />
      <BusyLabel :busy="isBusy" :label="$t('account.undo')" :busy-label="$t('edit.saving')" />
    </button>
    <ProblemNote v-if="problem" :text="problem" />
  </section>
</template>
