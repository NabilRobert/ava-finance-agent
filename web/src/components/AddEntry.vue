<script setup lang="ts">
// Adding an entry: written the way you'd say it ("kopi 35rb", read by Ava's rules) or
// typed into the form. Either way the answer is a draft, which the page shows (D20).
import { Paperclip } from 'lucide-vue-next'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { postJson } from '@/lib/api'
import { failureMessage } from '@/lib/failure'
import type { Draft } from '@/lib/types'
import BusyLabel from './BusyLabel.vue'
import EntryForm from './add/EntryForm.vue'

const WHY_NOT_A_DRAFT: Record<string, string> = {
  not_an_entry: 'add.notEntry',
  sensitive_number: 'add.sensitive',
  unreadable: 'add.unreadable',
}

const props = defineProps<{ businessId: string | null }>()
// reading: Ava is turning the message into a draft, so the page can show it's busy.
const emit = defineEmits<{ draft: [draft: Draft]; reading: [isReading: boolean] }>()
const file = defineModel<File | null>('file', { default: null })
const { t } = useI18n()
const message = ref('')
const note = ref('')
const isReading = ref(false)

function show(answer: Draft): void {
  if (answer.status === 'draft' || answer.status === 'choose_amount') {
    note.value = ''
    emit('draft', answer)
    return
  }
  note.value = t(WHY_NOT_A_DRAFT[answer.status] ?? 'draft.notSaved')
}

async function fromMessage(): Promise<void> {
  if (!message.value.trim() || isReading.value) return
  isReading.value = true
  emit('reading', true)
  try {
    show(await postJson<Draft>('/api/entries/drafts', { text: message.value, business_id: props.businessId }))
    message.value = ''
  } catch (error) {
    note.value = failureMessage(error)
  } finally {
    isReading.value = false
    emit('reading', false)
  }
}

function pick(event: Event): void {
  file.value = (event.target as HTMLInputElement).files?.[0] ?? null
}
</script>

<template>
  <div class="flex flex-col gap-5">
    <form class="flex flex-col gap-2.5" @submit.prevent="fromMessage">
      <label for="entry-text" class="kicker">{{ $t('add.write') }}</label>
      <textarea
        id="entry-text"
        v-model="message"
        rows="2"
        class="min-h-20 resize-none rounded-xs border-2 border-brand-ink bg-card px-4 py-3.5 text-[22px] text-ink placeholder:text-muted focus:outline-none"
        placeholder="kopi 35rb"
        @keydown.enter.exact.prevent="fromMessage"
      />
      <div class="flex flex-wrap items-center gap-2">
        <label class="btn btn-quiet cursor-pointer">
          <Paperclip class="size-[18px]" aria-hidden="true" />{{ file ? file.name : $t('add.pickFile') }}
          <input type="file" accept="image/*,application/pdf" class="sr-only" @change="pick" />
        </label>
        <span class="flex-1 text-sm text-muted italic max-sm:hidden">{{ $t('add.example') }}</span>
        <button class="btn btn-primary max-sm:flex-1" :disabled="isReading">
          <BusyLabel :busy="isReading" :label="$t('add.add')" :busy-label="$t('loading.reading')" />
        </button>
      </div>
    </form>
    <p v-if="note" class="m-0 text-neg" role="alert" data-test="note">{{ note }}</p>
    <section class="flex flex-col gap-3 border-t border-line pt-[18px]">
      <span class="kicker">{{ $t('add.orForm') }}</span>
      <EntryForm v-model:file="file" :business-id="businessId" @answer="show" @problem="note = $event" />
    </section>
  </div>
</template>
