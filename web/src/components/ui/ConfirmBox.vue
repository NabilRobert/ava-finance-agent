<script setup lang="ts">
// A question before something can't be undone (boards DeleteEntryConfirm, DeleteReceiptConfirm):
// an inline alert box inside the drawer or viewer, with the danger action and Batal. Focus
// moves to it, so a keyboard user lands on the choice. typedWord: for the gravest ones, the
// danger action waits until that word is typed (the admin's Delete data, D91). noteLabel: a
// short text the action needs (the admin's reason for a Freeze, D102), sent with confirm.
// noteMax caps it: a counter shows its length, and noteTooLong says why the action waits when
// it's over. Spaces around the note don't count, as they aren't sent. Escape is Cancel.
// tone 'go': a check before something that isn't a loss (the admin's Setujui, D136), in the
// brand colour. The default slot holds the lines to check, under the question. Each button's
// label stays on one line: on a phone where the two don't fit side by side, the row wraps and
// each takes the full width, rather than "Ya, perpanjang" breaking over two lines.
import { computed, onMounted, ref, useId } from 'vue'
import FieldProblem from './FieldProblem.vue'

const props = defineProps<{
  message: string
  confirmLabel: string
  busy?: boolean
  typedWord?: string
  typedLabel?: string
  noteLabel?: string
  noteMax?: number
  noteTooLong?: string // shown when the note is over noteMax
  tone?: 'danger' | 'go' // danger when left out
}>()
defineEmits<{ confirm: [note: string]; cancel: [] }>()
const box = ref<HTMLElement | null>(null)
const typed = ref('')
const note = ref('')
const isTypedRight = computed(() => !props.typedWord || typed.value.trim() === props.typedWord)
const noteHintId = useId()
const isNoteGiven = computed(() => !props.noteLabel || note.value.trim() !== '')
// Counted in characters, as Ava counts them: an input's maxlength counts UTF-16 units and
// would cut 200 emoji to 100.
const noteLength = computed(() => [...note.value.trim()].length)
const isNoteShort = computed(() => !props.noteMax || noteLength.value <= props.noteMax)
onMounted(() => box.value?.focus())
</script>

<template>
  <div
    ref="box"
    class="flex flex-col gap-3 rounded-2xl border-[1.5px] bg-card p-4 outline-none"
    :class="tone === 'go' ? 'border-brand' : 'border-neg'"
    role="alertdialog"
    :aria-label="message"
    tabindex="-1"
    data-test="confirm-box"
    @keydown.esc="$emit('cancel')"
  >
    <p class="m-0 text-[15px] font-semibold">{{ message }}</p>
    <slot />
    <label v-if="typedWord" class="flex flex-col gap-1 text-sm">
      {{ typedLabel }}
      <input v-model="typed" class="field font-mono" autocomplete="off" spellcheck="false" data-test="typed" />
    </label>
    <label v-if="noteLabel" class="flex flex-col gap-1 text-sm">
      {{ noteLabel }}
      <input
        v-model="note"
        class="field"
        :class="{ 'border-2 border-neg': !isNoteShort }"
        autocomplete="off"
        :aria-invalid="isNoteShort ? undefined : true"
        :aria-describedby="noteMax ? noteHintId : undefined"
        data-test="note"
      />
    </label>
    <span v-if="noteLabel && noteMax" :id="noteHintId" class="-mt-2 flex items-start gap-2 text-xs text-muted">
      <FieldProblem v-if="!isNoteShort && noteTooLong" :text="noteTooLong" data-test="note-too-long" />
      <span class="ml-auto tabular-nums" :class="{ 'font-semibold text-neg': !isNoteShort }" data-test="note-count"
        >{{ noteLength }} / {{ noteMax }}</span
      >
    </span>
    <div class="button-row flex-wrap">
      <button
        type="button"
        class="btn btn-sm flex-1 font-bold whitespace-nowrap"
        :class="tone === 'go' ? 'btn-primary' : 'bg-neg text-card'"
        :disabled="busy || !isTypedRight || !isNoteGiven || !isNoteShort"
        :aria-busy="busy"
        data-test="confirm"
        @click="$emit('confirm', note.trim())"
      >
        {{ confirmLabel }}
      </button>
      <button type="button" class="btn btn-sm btn-quiet flex-1 whitespace-nowrap" @click="$emit('cancel')">
        {{ $t('common.cancel') }}
      </button>
    </div>
  </div>
</template>
