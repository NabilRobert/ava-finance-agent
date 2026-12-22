<script setup lang="ts">
// A deletion that waits for its date, with one big button to undo it: the whole data's
// (boards AccountDeletion, DesktopAccountDeletion; DeletionPending) and the holdings'
// (board AsetDelete4; AssetsAccountSection). It rises in and its icon breathes. The caller
// gives the words and does the undo. `inset` is the desktop's version inside the privacy
// card; `wideUndo` stretches the button across a phone's card.
import { Trash2, Undo2 } from 'lucide-vue-next'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'

defineProps<{
  kicker?: string // hidden when inset
  title: string
  note: string
  undoLabel: string
  undoTest: string // the undo button's data-test
  busy: boolean
  problem: string
  inset?: boolean
  wideUndo?: boolean
}>()
const emit = defineEmits<{ undo: [] }>()
</script>

<template>
  <section
    class="yb-in flex flex-col gap-3"
    :class="
      inset ? 'rounded-[20px] border border-line bg-sunk p-5' : 'card rounded-3xl border-[1.5px] border-blush p-[18px]'
    "
    role="status"
  >
    <div class="flex items-center gap-3">
      <span class="dc-breathe grid size-11 shrink-0 place-items-center rounded-full bg-(--cat-red-tint) text-neg">
        <Trash2 class="size-5" aria-hidden="true" />
      </span>
      <span class="flex flex-col gap-0.5">
        <span v-if="kicker && !inset" class="kicker">{{ kicker }}</span>
        <h2 class="m-0 text-xl" :class="inset ? 'md:text-[22px]' : ''">{{ title }}</h2>
      </span>
    </div>
    <p class="m-0 text-sm leading-normal" :class="inset ? 'md:text-[15px]' : ''">{{ note }}</p>
    <button
      type="button"
      class="btn btn-primary"
      :class="wideUndo ? '' : 'w-fit'"
      :disabled="busy"
      :aria-busy="busy"
      :data-test="undoTest"
      @click="emit('undo')"
    >
      <Undo2 class="size-[18px]" aria-hidden="true" />
      <BusyLabel :busy="busy" :label="undoLabel" :busy-label="$t('loading.saving')" />
    </button>
    <ProblemNote v-if="problem" :text="problem" />
  </section>
</template>
