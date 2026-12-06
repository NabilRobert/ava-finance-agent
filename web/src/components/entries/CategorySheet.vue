<script setup lang="ts">
// The phone's category sheet: the entry, every category for its kind as a two-column
// grid, "Pakai juga untuk …", and one button that saves the choice.
import { Check, X } from 'lucide-vue-next'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { categoriesFor, colorOf } from '@/lib/categories'
import { useCategoryMove } from '@/lib/categoryMove'
import { formatMoney } from '@/lib/money'
import { shortDate } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import type { Entry } from '@/lib/types'
import BusyLabel from '@/components/BusyLabel.vue'
import OverlayPanel from '@/components/OverlayPanel.vue'
import ToggleSwitch from '@/components/ToggleSwitch.vue'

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
      <span class="h-[5px] w-10 self-center rounded-xs bg-line" aria-hidden="true" />
      <div class="flex items-start justify-between">
        <div class="flex min-w-0 flex-col gap-0.5">
          <span class="truncate text-2xl font-semibold">{{ entry.transaction_name }}</span>
          <span class="text-[15px] text-muted"
            >{{ formatMoney(entry.amount_minor, entry.currency) }} ·
            {{ shortDate(entry.occurred_on, locale as Lang) }} · {{ entry.category ?? t('move.noCategory') }}</span
          >
        </div>
        <button
          type="button"
          class="-mt-1.5 -mr-2.5 grid size-11 shrink-0 place-items-center text-muted"
          :aria-label="$t('edit.close')"
          @click="emit('close')"
        >
          <X class="size-5" aria-hidden="true" />
        </button>
      </div>
      <span class="kicker">{{ $t('common.category') }}</span>
      <div class="grid grid-cols-2 gap-2" role="radiogroup" :aria-label="$t('common.category')">
        <button
          v-for="category in categoriesFor(entry.direction)"
          :key="category"
          type="button"
          role="radio"
          class="flex h-12 items-center gap-2.5 rounded-xs px-3 text-base"
          :class="category === chosen ? 'border-2 border-brand-ink bg-sunk font-semibold' : 'border border-line'"
          :aria-checked="category === chosen"
          @click="chosen = category"
        >
          <span class="size-2.5 shrink-0 rounded-xs" :style="{ background: colorOf(category) }" />
          <span class="truncate">{{ category }}</span>
          <Check v-if="category === chosen" class="ml-auto size-4 shrink-0 text-brand-ink" aria-hidden="true" />
        </button>
      </div>
      <div class="flex min-h-12 items-center gap-3 text-base">
        <span class="flex-1 leading-snug">{{ $t('move.rememberLong', { word }) }}</span>
        <ToggleSwitch v-model="remember" large :label="$t('move.rememberLong', { word })" />
      </div>
      <p v-if="problem" class="m-0 text-sm text-neg" role="alert">{{ problem }}</p>
      <button class="btn btn-primary h-[50px]" :disabled="isSaving || !chosen" :aria-busy="isSaving" @click="save">
        <BusyLabel
          :busy="isSaving"
          :label="$t('move.saveTo', { category: chosen || '…' })"
          :busy-label="$t('edit.saving')"
        />
      </button>
    </div>
  </OverlayPanel>
</template>
