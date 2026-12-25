<script setup lang="ts">
// The phone's category sheet: the entry, every category for its kind as the round-icon
// grid (board Kategori), "Pakai juga untuk …", and one button that saves the choice.
import QuickAddCategory from '@/components/categories/QuickAddCategory.vue'
import { X } from 'lucide-vue-next'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { categoriesFor } from '@/lib/categories'
import { useCategoryMove } from '@/lib/categoryMove'
import { formatMoney } from '@/lib/money'
import { shortDate } from '@/lib/month'
import type { Entry } from '@/lib/types'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import OverlayPanel from '@/components/ui/OverlayPanel.vue'
import ToggleSwitch from '@/components/ui/ToggleSwitch.vue'
import CategoryGrid from './CategoryGrid.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'

const props = defineProps<{ entry: Entry; businessId: string | null }>()
const emit = defineEmits<{ changed: [entry: Entry]; close: [] }>()
const { t, locale } = useI18n()
const chosen = ref(props.entry.category ?? '')
const { remember, isSaving, problem, moveTo } = useCategoryMove(
  () => props.entry,
  () => props.businessId,
)
const word = props.entry.transaction_name.toLowerCase()

async function save(): Promise<void> {
  if (!chosen.value || chosen.value === props.entry.category) return emit('close')
  const changed = await moveTo(chosen.value)
  if (changed) emit('changed', changed)
}
</script>

<template>
  <OverlayPanel kind="sheet" :label="$t('move.open', { name: entry.transaction_name })" @close="emit('close')">
    <div class="flex flex-col gap-4 px-5 pt-2.5 pb-[34px]">
      <span class="h-1 w-10 self-center rounded-sm bg-(--other)" aria-hidden="true" />
      <div class="flex items-start justify-between">
        <div class="flex min-w-0 flex-col gap-0.5">
          <h2 class="m-0 truncate text-2xl leading-tight">{{ entry.transaction_name }}</h2>
          <span class="text-[15px] text-muted"
            >{{ formatMoney(entry.amount_minor, entry.currency) }} · {{ shortDate(entry.occurred_on, locale) }} ·
            {{ entry.category ?? t('move.noCategory') }}</span
          >
        </div>
        <button
          type="button"
          class="grid size-11 shrink-0 place-items-center rounded-full bg-sunk text-ink"
          :aria-label="$t('edit.close')"
          @click="emit('close')"
        >
          <X class="size-5" aria-hidden="true" />
        </button>
      </div>
      <span class="kicker">{{ $t('common.category') }}</span>
      <CategoryGrid v-model="chosen" :categories="categoriesFor(entry.direction)" :label="$t('common.category')" />
      <QuickAddCategory :direction="entry.direction" :business-id="businessId" @added="chosen = $event" />
      <div class="flex min-h-12 items-center gap-3 text-base">
        <span class="min-w-0 flex-1 leading-snug wraps-anywhere">{{ $t('move.rememberLong', { word }) }}</span>
        <ToggleSwitch v-model="remember" :label="$t('move.rememberLong', { word })" />
      </div>
      <ProblemNote v-if="problem" :text="problem" />
      <!-- A category name runs to 40 characters, so the label wraps rather than running off the button. -->
      <button
        class="btn btn-primary h-auto min-h-[50px] py-2.5 text-center whitespace-normal"
        :disabled="isSaving || !chosen"
        :aria-busy="isSaving"
        @click="save"
      >
        <BusyLabel
          :busy="isSaving"
          :label="$t('move.saveTo', { category: chosen || '…' })"
          :busy-label="$t('edit.saving')"
        />
      </button>
    </div>
  </OverlayPanel>
</template>
