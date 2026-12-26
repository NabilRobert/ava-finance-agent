<script setup lang="ts">
// The entries an answer came from, slid in like a bookmark tab once the answer ends: the
// count, then the rows themselves, open until folded away. A desktop lists them with a
// "Struk" button where there is a receipt; a phone shows Catatan's sideways-scrolling table
// (board Ask), so its category and receipt work as they do there. The rows are found among
// the newest entries; an older one is still counted (D32). A total covers more entries than
// the answer cites (bug 128): the count is the total's, from Yosan, and the rows its examples.
import { ChevronDown, FileSearch, Lock } from 'lucide-vue-next'
import { computed, defineAsyncComponent, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { getJson } from '@/lib/api'
import { formatMoney } from '@/lib/money'
import { shortDate } from '@/lib/month'
import type { Entry, EntryList } from '@/lib/types'
import EntryCards from '@/components/entries/EntryCards.vue'

// Loaded when first shown (opened on demand), so the page itself loads less.
const ReceiptViewer = defineAsyncComponent(() => import('@/components/receipts/ReceiptViewer.vue'))

// count: how many entries the answer's totals cover, from Yosan; 0 when it searched none.
const props = defineProps<{ ids: string[]; count: number; businessId: string | null }>()
const { locale } = useI18n()
const router = useRouter()
const known = ref<Entry[]>([])
const viewingId = ref('')
const viewed = computed(() => known.value.find((entry) => entry.entry_id === viewingId.value))
const isOpen = ref(true)
const rows = computed(() =>
  props.ids.map((id) => known.value.find((entry) => entry.entry_id === id)).filter((e): e is Entry => Boolean(e)),
)
const total = computed(() => Math.max(props.count, props.ids.length))
const isExamples = computed(() => rows.value.length > 0 && total.value > rows.value.length)

async function loadKnown(): Promise<void> {
  try {
    known.value = (await getJson<EntryList>('/api/entries', { business_id: props.businessId })).entries
  } catch {
    known.value = [] // the count still shows; only the rows are missing
  }
}

onMounted(loadKnown)
</script>

<template>
  <div class="border-t border-line bg-sunk animate-tab">
    <!-- On a phone with larger text the line wraps (the button grows) rather than being cut off. -->
    <button
      class="flex min-h-10 w-full items-center gap-2.5 px-[18px] text-left text-sm text-muted max-md:py-2"
      :aria-expanded="isOpen"
      :aria-label="$t('ask.showSources')"
      @click="isOpen = !isOpen"
    >
      <FileSearch class="size-4 shrink-0 text-ink" aria-hidden="true" />
      <span class="min-w-0 text-ink md:whitespace-nowrap">{{ $t('ask.sources', { n: total }) }}</span>
      <span class="ml-auto flex items-center gap-1.5 whitespace-nowrap max-sm:hidden"
        ><Lock class="size-3.5" aria-hidden="true" />{{ $t('ask.onlyYours') }}</span
      >
      <ChevronDown
        v-if="rows.length"
        class="size-4 shrink-0 transition-transform duration-(--dur-ui) max-sm:ml-auto"
        :class="isOpen ? 'rotate-180' : ''"
        aria-hidden="true"
      />
    </button>
    <p v-if="isOpen && isExamples" class="m-0 px-[18px] pb-2 text-[13px] text-muted" data-test="sources-examples">
      {{ $t('ask.sourcesExamples', { n: rows.length }, rows.length) }}
    </p>
    <EntryCards
      v-if="isOpen && rows.length"
      class="rounded-none! shadow-none! md:hidden"
      :label="$t('ask.sourcesTable')"
      :entries="rows"
      :business-id="businessId"
      @edit="router.push('/entries')"
      @view="viewingId = $event.entry_id"
      @changed="loadKnown"
    />
    <ul v-if="isOpen && rows.length" class="m-0 list-none bg-card p-0 max-md:hidden">
      <li
        v-for="entry in rows"
        :key="entry.entry_id"
        class="grid h-10 grid-cols-[52px_minmax(0,1fr)_auto_auto] items-center gap-3 border-t border-line px-[18px] text-[15px] md:grid-cols-[64px_minmax(0,1fr)_auto_auto_92px] md:gap-4"
      >
        <span class="text-muted">{{ shortDate(entry.occurred_on, locale) }}</span>
        <span class="truncate">{{ entry.transaction_name }}</span>
        <span class="text-muted max-md:hidden">{{ entry.category ?? 'Lainnya' }}</span>
        <span :class="entry.direction === 'income' ? 'text-pos' : ''">{{
          formatMoney(entry.amount_minor, entry.currency)
        }}</span>
        <span class="flex justify-end">
          <button
            v-if="entry.receipts?.length"
            type="button"
            class="flex h-[30px] items-center gap-1.5 rounded-xl border border-line px-2 text-[13px] text-ink transition duration-(--dur-ui) hover:bg-sunk active:translate-y-px"
            data-test="cited-receipt"
            @click="viewingId = entry.entry_id"
          >
            <span
              class="h-[18px] w-3.5 border border-line bg-[#fbfaf7] bg-[repeating-linear-gradient(to_bottom,transparent_0_3px,#cfd3d3_3px_4px)] bg-size-[70%_100%] bg-center bg-no-repeat"
              aria-hidden="true"
            />{{ $t('receipt.label') }}
          </button>
        </span>
      </li>
    </ul>
    <ReceiptViewer
      v-if="viewed?.receipts?.length"
      :entry="viewed"
      :business-id="businessId"
      @close="viewingId = ''"
      @changed="loadKnown"
      @edit="router.push('/entries')"
    />
  </div>
</template>
