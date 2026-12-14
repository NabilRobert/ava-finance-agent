<script setup lang="ts">
// Step 4 of deleting holdings (board AsetDelete4, D57): the date they go, that they're
// hidden until then and the bot reminds the day before, and one big button to undo it. It
// rises in and its icon breathes, like the whole-data deletion's card (DeletionPending), whose
// words and call differ.
import { Trash2, Undo2 } from 'lucide-vue-next'
import { DELETE_STEPS } from '@/lib/holdingDeletion'
import BusyLabel from '@/components/BusyLabel.vue'
import ProblemNote from '@/components/ProblemNote.vue'

defineProps<{ date: string; count: number; busy: boolean; problem: string }>()
const emit = defineEmits<{ undo: [] }>()
</script>

<template>
  <section
    class="yb-in card flex flex-col gap-3 rounded-3xl border-[1.5px] border-blush p-[18px]"
    role="status"
    data-test="assets-deletion-pending"
  >
    <div class="flex items-center gap-3">
      <span class="dc-breathe grid size-11 shrink-0 place-items-center rounded-full bg-(--cat-red-tint) text-neg">
        <Trash2 class="size-5" aria-hidden="true" />
      </span>
      <span class="flex flex-col gap-0.5">
        <span class="kicker">{{ $t('assets.delete.kicker', { n: DELETE_STEPS, total: DELETE_STEPS }) }}</span>
        <h2 class="m-0 text-xl">{{ $t('assets.delete.scheduledTitle', { date }) }}</h2>
      </span>
    </div>
    <p class="m-0 text-sm leading-normal">{{ $t('assets.delete.scheduledNote', { n: count, date }) }}</p>
    <button
      type="button"
      class="btn btn-primary w-fit"
      :disabled="busy"
      :aria-busy="busy"
      data-test="undo-assets-deletion"
      @click="emit('undo')"
    >
      <Undo2 class="size-[18px]" aria-hidden="true" />
      <BusyLabel :busy="busy" :label="$t('assets.delete.undo')" :busy-label="$t('loading.saving')" />
    </button>
    <ProblemNote v-if="problem" :text="problem" />
  </section>
</template>
