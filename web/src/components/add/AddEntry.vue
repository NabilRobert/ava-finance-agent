<script setup lang="ts">
// Adding an entry: written the way you'd say it ("kopi 35rb", read by Ava's rules) or
// typed into the form. Either way the answer is a draft, which the page shows (D20).
// On a phone only one of the two shows at a time, as in the design. The written one has its
// own spending-or-income switch: Otomatis (the default) lets the words decide ("gaji …
// masuk" is income); a pick wins over them. The written form is a
// brand card on a phone (board Add), drifting at the page's pace like the other patterned cards
// (pattern.css: drift-with-page), and a bordered card on a desktop (board DesktopAdd).
import type { Option } from '@/lib/options'
import { ArrowRight, Paperclip } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { postJson } from '@/lib/api'
import { failureMessage } from '@/lib/failure'
import { nameWaitNote } from '@/lib/nameQuestion'
import { receiptLimits, withinLimits } from '@/lib/receipts'
import type { Draft, Entry } from '@/lib/types'
import BusyLabel from '../ui/BusyLabel.vue'
import NoteBox, { type NoteKind } from '../ui/NoteBox.vue'
import SegmentedControl from '../ui/SegmentedControl.vue'
import EntryForm from './EntryForm.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'

const WHY_NOT_A_DRAFT: Record<string, { kind: NoteKind; key: string }> = {
  not_an_entry: { kind: 'question', key: 'add.notEntry' },
  sensitive_number: { kind: 'lock', key: 'add.sensitive' },
  unreadable: { kind: 'alert', key: 'add.unreadable' },
}

type Mode = 'write' | 'form'
type WrittenDirection = '' | Entry['direction'] // '': read from the words

const props = defineProps<{ businessId: string | null }>()
// draft: with what was written (quoted if the amount is unclear) and a category picked on
// the form. reading: Ava is turning the message into a draft.
const emit = defineEmits<{ draft: [draft: Draft, raw: string, category: string]; reading: [isReading: boolean] }>()
const files = defineModel<File[]>('files', { default: () => [] })
const { t, locale } = useI18n()
const message = ref('')
const note = ref<{ kind: NoteKind; text: string } | null>(null)
const isReading = ref(false)
const mode = ref<Mode>('write') // on a phone: the writing box or the form
const writtenDirection = ref<WrittenDirection>('')
const writtenDirections = computed((): Option<WrittenDirection>[] => [
  { value: '', label: t('add.auto') },
  { value: 'spending', label: t('common.spending') },
  { value: 'income', label: t('common.income') },
])
const modes = computed((): Option<Mode>[] => [
  { value: 'write', label: t('add.tabWrite') },
  { value: 'form', label: t('add.tabForm') },
])

function show(answer: Draft, raw = '', category = ''): void {
  if (answer.status === 'draft' || answer.status === 'choose_amount') {
    note.value = null
    emit('draft', answer, raw, category)
    return
  }
  const waiting = nameWaitNote(answer.status, raw)
  if (waiting) {
    note.value = waiting
    return
  }
  const why = WHY_NOT_A_DRAFT[answer.status] ?? { kind: 'alert', key: 'draft.notSaved' }
  note.value = { kind: why.kind, text: t(why.key) }
}

async function fromMessage(): Promise<void> {
  const text = message.value.trim()
  if (!text || isReading.value) return
  isReading.value = true
  emit('reading', true)
  try {
    const picked = writtenDirection.value ? { direction: writtenDirection.value } : {} // none: the words decide
    const body = { text, business_id: props.businessId, ...picked }
    show(await postJson<Draft>('/api/entries/drafts', body), text)
    message.value = ''
  } catch (error) {
    note.value = { kind: 'alert', text: failureMessage(error) }
  } finally {
    isReading.value = false
    emit('reading', false)
  }
}

const fileProblem = ref('')

function pick(event: Event): void {
  const input = event.target as HTMLInputElement
  const kept = withinLimits([...files.value, ...(input.files ?? [])], 0)
  files.value = kept.files
  fileProblem.value = kept.problem
  input.value = ''
}
</script>

<template>
  <div class="flex flex-col gap-5">
    <SegmentedControl
      v-if="mode === 'form'"
      v-model="mode"
      class="md:hidden"
      :options="modes"
      :label="$t('add.write')"
      stretch
    />
    <form
      class="drift-with-page flex flex-col gap-2.5 max-md:rounded-3xl max-md:bg-pattern-brand max-md:p-4 max-md:text-on-brand"
      :class="mode === 'form' ? 'max-md:hidden' : ''"
      @submit.prevent="fromMessage"
    >
      <label for="entry-text" class="kicker max-md:text-on-brand-muted!">{{ $t('add.write') }}</label>
      <SegmentedControl
        v-model="writtenDirection"
        class="md:hidden"
        :options="writtenDirections"
        :label="$t('add.writtenDirection')"
        stretch
        dense
        on-brand
      />
      <SegmentedControl
        v-model="writtenDirection"
        class="self-start max-md:hidden"
        :options="writtenDirections"
        :label="$t('add.writtenDirection')"
        dense
      />
      <div class="flex flex-col gap-2.5 md:card md:gap-3 md:border-2 md:border-brand md:px-4 md:pt-4 md:pb-3">
        <textarea
          id="entry-text"
          v-model="message"
          rows="2"
          class="min-w-0 resize-none text-ink caret-plum placeholder:text-muted focus:outline-none max-md:h-16 max-md:rounded-2xl max-md:border-2 max-md:border-gold max-md:bg-card max-md:px-3.5 max-md:py-3 max-md:text-[17px] md:min-h-16 md:bg-transparent md:px-1 md:py-0.5 md:text-[22px]"
          :placeholder="$t('common.exampleEntry')"
          @keydown.enter.exact.prevent="fromMessage"
        />
        <div class="flex items-center gap-2.5">
          <!-- On a phone the file's name gives way (it truncates) so Add stays on screen. -->
          <label
            class="flex shrink-0 cursor-pointer items-center gap-2 rounded-2xl border px-3.5 text-sm font-semibold max-md:min-w-0 max-md:shrink max-md:h-[46px] max-md:border-on-brand/35 max-md:bg-on-brand/10 md:h-[42px] md:rounded-[14px] md:border-line md:bg-page"
          >
            <Paperclip class="size-[18px]" aria-hidden="true" />
            <span class="max-w-40 truncate">{{
              files.length === 1
                ? files[0]?.name
                : files.length
                  ? $t('receipt.ready', { n: files.length })
                  : $t('add.pickFile')
            }}</span>
            <input type="file" accept="image/*,application/pdf" multiple class="sr-only" @change="pick" />
          </label>
          <span class="flex-1 text-[13px] text-muted italic max-md:hidden">{{ $t('add.example') }}</span>
          <button
            class="btn max-md:btn-plum max-md:flex-1 md:btn-primary md:h-11 md:rounded-[14px] md:px-5"
            :disabled="isReading"
            :aria-busy="isReading"
          >
            <BusyLabel :busy="isReading" :label="$t('add.add')" :busy-label="$t('loading.reading')" />
            <ArrowRight class="size-[18px] max-md:hidden" aria-hidden="true" />
          </button>
        </div>
      </div>
      <div class="flex items-center justify-between gap-3 text-[13px] md:hidden">
        <button type="button" class="font-bold text-gold" @click="mode = 'form'">{{ $t('add.orForm') }}</button>
        <span class="truncate text-on-brand-muted italic">{{ $t('add.example') }}</span>
      </div>
    </form>
    <ProblemNote v-if="fileProblem" :text="t(fileProblem, receiptLimits(locale))" />
    <NoteBox v-if="note" :kind="note.kind" :text="note.text" data-test="note" />
    <section
      class="flex flex-col gap-3.5 md:card md:px-6 md:py-[22px]"
      :class="mode === 'write' ? 'max-md:hidden' : ''"
    >
      <span class="kicker max-md:hidden">{{ $t('add.orForm') }}</span>
      <EntryForm
        v-model:files="files"
        :business-id="businessId"
        @answer="(draft, category) => show(draft, '', category)"
        @problem="note = { kind: 'alert', text: $event }"
      />
    </section>
  </div>
</template>
