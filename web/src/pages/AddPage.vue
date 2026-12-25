<script setup lang="ts">
// Adding an entry: the writing box and the form on the left; the draft waiting for Save,
// and the latest entries, on the right. Receipts picked before saving (up to five) are
// attached to the entry as soon as it is saved.
import { LoaderCircle } from 'lucide-vue-next'
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { getJson } from '@/lib/api'
import { savedReceiptMessage } from '@/lib/failure'
import { formatMoney } from '@/lib/money'
import { shortDate } from '@/lib/month'
import { attachReceipts } from '@/lib/receipts'
import { session } from '@/lib/session'
import type { Draft, Entry, EntryList, SavedEntry } from '@/lib/types'
import AddEntry from '@/components/add/AddEntry.vue'
import DraftCard from '@/components/add/DraftCard.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'

const RECENT_SHOWN = 5 // the design's "Baru dicatat" list

const { locale } = useI18n()
const draft = ref<Draft | null>(null)
const isReading = ref(false)
const draftColumn = ref<HTMLElement | null>(null)
const draftRaw = ref('') // what was written, quoted if Ava asks which amount
const draftCategory = ref('') // picked on the form, sent on Save
const receipts = ref<File[]>([])
const justSaved = ref<SavedEntry[]>([])
const earlier = ref<Entry[]>([]) // the latest entries already saved, so the column is never blank
const problem = ref('')
const recent = computed(() => {
  const savedIds = new Set(justSaved.value.map((entry) => entry.entry_id))
  const older = earlier.value.filter((entry) => !savedIds.has(entry.entry_id))
  return [...justSaved.value, ...older].slice(0, RECENT_SHOWN)
})

async function loadEarlier(): Promise<void> {
  try {
    const list = await getJson<EntryList>('/api/entries', { business_id: session.businessId })
    earlier.value = list.entries.slice(0, RECENT_SHOWN)
  } catch {
    earlier.value = [] // only the list beside the form; adding still works
  }
}

onMounted(loadEarlier)
watch(() => session.businessId, loadEarlier)

async function attach(entry: SavedEntry, files: File[]): Promise<void> {
  try {
    await attachReceipts(entry, files, session.businessId)
  } catch (error) {
    problem.value = savedReceiptMessage(error) // the entry is saved; only the receipt was refused
  }
}

// On a phone the draft lands below the form, out of sight: bring it into view.
async function show(answer: Draft, raw: string, category: string): Promise<void> {
  draft.value = answer
  draftRaw.value = raw
  draftCategory.value = category
  await nextTick()
  draftColumn.value?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' }) // ?. : jsdom has no scrollIntoView
}

async function saved(entry: SavedEntry): Promise<void> {
  draft.value = null
  justSaved.value = [entry, ...justSaved.value]
  problem.value = ''
  if (receipts.value.length) await attach(entry, receipts.value)
  receipts.value = []
}
</script>

<template>
  <div class="grid grid-cols-1 gap-8 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] lg:gap-10">
    <AddEntry v-model:files="receipts" :business-id="session.businessId" @draft="show" @reading="isReading = $event" />
    <div ref="draftColumn" class="flex flex-col gap-4">
      <section v-if="isReading" class="card flex flex-col gap-3 rounded-[22px] p-5" role="status">
        <span class="flex items-center gap-2 text-sm text-muted">
          <LoaderCircle class="size-4 animate-spin" aria-hidden="true" />{{ $t('loading.reading') }}
        </span>
        <span class="loading-bar h-2.5 w-[55%] rounded-[5px] bg-line" />
        <span class="loading-bar h-[22px] w-[35%] rounded-lg bg-line" />
        <span class="loading-bar h-2.5 w-[45%] rounded-[5px] bg-line" />
      </section>
      <DraftCard
        v-else-if="draft"
        :key="draft.draft_id"
        :draft="draft"
        :raw="draftRaw"
        :preset-category="draftCategory"
        :business-id="session.businessId"
        @saved="saved"
        @closed="draft = null"
      />
      <section v-else class="flex flex-col gap-3 max-lg:hidden" data-test="draft-empty">
        <span class="kicker">{{ $t('add.draftKicker') }}</span>
        <p
          class="m-0 rounded-[22px] border border-dashed border-(--other) px-[18px] py-5 text-[15px] leading-normal text-muted"
        >
          {{ $t('add.draftEmpty') }}
        </p>
      </section>
      <ProblemNote v-if="problem" :text="problem" />
      <section class="flex flex-col gap-0.5 pt-2" data-test="just-saved">
        <div class="flex items-baseline justify-between gap-3">
          <span class="kicker">{{ $t('add.justSaved') }}</span>
          <RouterLink v-if="recent.length" to="/entries" class="text-sm font-semibold">{{
            $t('common.viewAll')
          }}</RouterLink>
        </div>
        <span v-if="!recent.length" class="py-2 text-[15px] text-muted">{{ $t('add.nothingYet') }}</span>
        <div
          v-for="entry in recent"
          :key="entry.entry_id"
          class="grid grid-cols-[minmax(0,1fr)_auto] gap-2.5 border-b border-line py-2.5 text-[15px] last-of-type:border-b-0"
          :class="justSaved[0]?.entry_id === entry.entry_id ? 'animate-drop' : ''"
        >
          <span class="truncate font-semibold"
            ><span :class="justSaved[0]?.entry_id === entry.entry_id ? 'highlighter' : ''">{{
              entry.transaction_name
            }}</span>
            <span class="text-[13px] font-medium text-muted">· {{ shortDate(entry.occurred_on, locale) }}</span></span
          >
          <span class="font-bold" :class="entry.direction === 'income' ? 'text-pos' : 'text-neg'"
            >{{ entry.direction === 'income' ? '+' : '' }}{{ formatMoney(entry.amount_minor, entry.currency) }}</span
          >
        </div>
      </section>
    </div>
  </div>
</template>
