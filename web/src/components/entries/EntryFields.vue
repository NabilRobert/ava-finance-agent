<script setup lang="ts">
// An entry's fields, laid out as the design (board EntryDrawer): Nama across, Jumlah, then
// Tanggal and Waktu side by side, Jenis, then Kategori. On a phone the category is a button
// ("Kategori: Belanja") that opens the round-icon picker; a desktop keeps a menu. Switching
// the kind offers that kind's categories. Shared by the person's edit drawer and the admin's
// fix drawer, which can't change the kind.
import { ChevronDown, ChevronRight } from 'lucide-vue-next'
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { categoriesFor } from '@/lib/categories'
import type { EditedEntry } from '@/lib/entryForm'
import { currencySymbol } from '@/lib/money'
import CategoryIcon from '@/components/categories/CategoryIcon.vue'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'

// Loaded when first shown (opened on demand), so the page itself loads less.
const CategoryPickerSheet = defineAsyncComponent(() => import('./CategoryPickerSheet.vue'))

const { currency, canChangeKind = true } = defineProps<{ currency: string; canChangeKind?: boolean }>()
const edited = defineModel<EditedEntry>({ required: true })
const { t } = useI18n()
const isPicking = ref(false)
const directions = computed(() => [
  { value: 'spending' as const, label: t('common.spending') },
  { value: 'income' as const, label: t('common.income') },
])
const categories = computed(() => categoriesFor(edited.value.direction))
const categoryName = computed(() => edited.value.category || t('edit.pickCategory'))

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
      <span class="field-label">{{ $t('common.name') }}</span>
      <input v-model="edited.name" class="field h-11 bg-page" data-test="edit-name" />
    </label>
    <label class="col-span-2 flex flex-col gap-1.5">
      <span class="field-label">{{ $t('common.amount') }}</span>
      <span class="field flex h-11 items-center gap-2 bg-page focus-within:border-2 focus-within:border-brand">
        <span class="text-muted">{{ currencySymbol(currency) }}</span>
        <input
          v-model="edited.amount"
          class="min-w-0 flex-1 bg-transparent focus:outline-none"
          inputmode="numeric"
          data-test="edit-amount"
        />
      </span>
    </label>
    <label class="flex min-w-0 flex-col gap-1.5">
      <span class="field-label">{{ $t('common.date') }}</span>
      <input v-model="edited.date" type="date" class="field h-11 min-w-0 bg-page" />
    </label>
    <label class="flex min-w-0 flex-col gap-1.5">
      <span class="field-label">{{ $t('common.time') }}</span>
      <input v-model="edited.time" type="time" class="field h-11 min-w-0 bg-page" data-test="edit-time" />
    </label>
    <div v-if="canChangeKind" class="col-span-2 flex flex-col gap-1.5">
      <span class="field-label">{{ $t('edit.kind') }}</span>
      <SegmentedControl v-model="edited.direction" :options="directions" :label="$t('edit.kind')" stretch />
    </div>
    <div class="col-span-2 flex flex-col gap-1.5 md:hidden">
      <span class="field-label">{{ $t('common.category') }}</span>
      <!-- A least height, not a fixed one: a long category name (up to 40 characters) wraps
           onto a second line with larger text, and the field grows to hold it. -->
      <button
        type="button"
        class="field flex h-auto min-h-11 items-center gap-2.5 bg-page py-2 pr-3 pl-1.5 text-left"
        :aria-label="$t('edit.categoryIs', { name: categoryName })"
        data-test="edit-category-button"
        @click="isPicking = true"
      >
        <CategoryIcon :category="edited.category || null" size="sm" />
        <span class="min-w-0 flex-1 leading-snug" :class="edited.category ? '' : 'text-muted'">{{ categoryName }}</span>
        <ChevronRight class="size-4 text-muted" aria-hidden="true" />
      </button>
    </div>
    <label class="col-span-2 flex flex-col gap-1.5 max-md:hidden">
      <span class="field-label">{{ $t('common.category') }}</span>
      <span class="field relative flex h-11 items-center gap-2.5 bg-page pl-1.5 focus-within:border-brand">
        <CategoryIcon :category="edited.category || null" size="sm" />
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
    <CategoryPickerSheet
      v-if="isPicking"
      v-model="edited.category"
      :categories="categories"
      @close="isPicking = false"
    />
  </div>
</template>
