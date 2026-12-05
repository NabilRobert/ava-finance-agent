<script setup lang="ts">
// The entries an answer came from, slid in like a bookmark tab once the answer ends: the
// count, then the rows themselves (open on a desktop, behind a chevron on a phone). The
// rows are found among the newest entries; an older one is still counted.
import { ChevronDown, Lock } from 'lucide-vue-next'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { getJson } from '@/lib/api'
import { formatMoney } from '@/lib/money'
import { shortDate } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import type { Entry, EntryList } from '@/lib/types'

const DESKTOP = '(min-width: 768px)'

const props = defineProps<{ ids: string[]; businessId: string | null }>()
const { locale } = useI18n()
const known = ref<Entry[]>([])
const isOpen = ref(window.matchMedia?.(DESKTOP).matches ?? true)
const rows = computed(() =>
  props.ids.map((id) => known.value.find((entry) => entry.entry_id === id)).filter((e): e is Entry => Boolean(e)),
)

onMounted(async () => {
  try {
    known.value = (await getJson<EntryList>('/api/entries', { business_id: props.businessId })).entries
  } catch {
    known.value = [] // the count still shows; only the rows are missing
  }
})
</script>

<template>
  <div class="border-t border-line bg-sunk animate-tab">
    <button
      class="flex h-10 w-full items-center gap-2.5 px-[18px] text-left text-sm text-muted"
      :aria-expanded="isOpen"
      :aria-label="$t('ask.showSources')"
      @click="isOpen = !isOpen"
    >
      <span class="whitespace-nowrap text-ink">{{ $t('ask.sources', { n: ids.length }) }}</span>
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
    <ul v-if="isOpen && rows.length" class="m-0 list-none bg-card p-0">
      <li
        v-for="entry in rows"
        :key="entry.entry_id"
        class="grid h-10 grid-cols-[52px_minmax(0,1fr)_auto] items-center gap-3 border-t border-line px-[18px] text-[15px] md:grid-cols-[64px_minmax(0,1fr)_auto_auto] md:gap-4"
      >
        <span class="text-muted">{{ shortDate(entry.occurred_on, locale as Lang) }}</span>
        <span class="truncate">{{ entry.transaction_name }}</span>
        <span class="text-muted max-md:hidden">{{ entry.category ?? 'Lainnya' }}</span>
        <span :class="entry.direction === 'income' ? 'text-pos' : ''">{{
          formatMoney(entry.amount_minor, entry.currency)
        }}</span>
      </li>
    </ul>
  </div>
</template>
