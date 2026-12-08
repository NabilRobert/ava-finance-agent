<script setup lang="ts">
// An entry's fields, laid out as the design: Nama across, Jumlah, then Tanggal and Waktu
// side by side, Jenis, then Kategori. Switching the kind offers that kind's categories.
// Shared by the person's edit drawer and the admin's fix drawer, which can't change the kind.
import { ChevronDown } from 'lucide-vue-next'
import { computed, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { categoriesFor, colorOf } from '@/lib/categories'
import type { EditedEntry } from '@/lib/entryForm'
import { currencySymbol } from '@/lib/money'
import SegmentedControl from '@/components/SegmentedControl.vue'

const { currency, canChangeKind = true } = defineProps<{ currency: string; canChangeKind?: boolean }>()
const edited = defineModel<EditedEntry>({ required: true })
const { t } = useI18n()
const directions = computed(() => [
  { value: 'spending' as const, label: t('common.spending') },
  { value: 'income' as const, label: t('common.income') },
])
const categories = computed(() => categoriesFor(edited.value.direction))

watch(
  () => edited.value.direction,
  () => {
    if (!categories.value.includes(edited.value.category)) edited.value.category = ''
  },
)
</script>

<template>
  <div class="grid grid-cols-2 gap-3">
    <label class="col-span-2 flex flex-col gap-1.5">
      <span class="text-sm text-muted">{{ $t('common.name') }}</span>
      <input v-model="edited.name" class="field h-[46px]" data-test="edit-name" />
    </label>
    <label class="col-span-2 flex flex-col gap-1.5">
      <span class="text-sm text-muted">{{ $t('common.amount') }}</span>
      <span class="field flex h-[46px] items-center gap-2 focus-within:border-2 focus-within:border-brand-ink">
        <span class="text-muted">{{ currencySymbol(currency) }}</span>
        <input
          v-model="edited.amount"
          class="min-w-0 flex-1 bg-transparent focus:outline-none"
          inputmode="numeric"
          data-test="edit-amount"
        />
      </span>
    </label>
    <label class="flex flex-col gap-1.5">
      <span class="text-sm text-muted">{{ $t('common.date') }}</span>
      <input v-model="edited.date" type="date" class="field h-[46px]" />
    </label>
    <label class="flex flex-col gap-1.5">
      <span class="text-sm text-muted">{{ $t('common.time') }}</span>
      <input v-model="edited.time" type="time" class="field h-[46px]" data-test="edit-time" />
    </label>
    <div v-if="canChangeKind" class="col-span-2 flex flex-col gap-1.5">
      <span class="text-sm text-muted">{{ $t('edit.kind') }}</span>
      <SegmentedControl v-model="edited.direction" :options="directions" :label="$t('edit.kind')" stretch />
    </div>
    <label class="col-span-2 flex flex-col gap-1.5">
      <span class="text-sm text-muted">{{ $t('common.category') }}</span>
      <span class="field relative flex h-[46px] items-center gap-2 focus-within:border-brand-ink">
        <span
          class="size-[9px] shrink-0 rounded-xs"
          :style="{ background: edited.category ? colorOf(edited.category) : 'var(--color-plum)' }"
        />
        <select
          v-model="edited.category"
          class="min-w-0 flex-1 appearance-none bg-transparent focus:outline-none"
          data-test="edit-category"
        >
          <option value="" disabled>{{ $t('edit.pickCategory') }}</option>
          <option v-for="choice in categories" :key="choice" :value="choice">{{ choice }}</option>
        </select>
        <ChevronDown class="pointer-events-none size-4 text-muted" aria-hidden="true" />
      </span>
    </label>
  </div>
</template>
