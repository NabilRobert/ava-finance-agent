<script setup lang="ts">
// Account's "Your categories" (D60): the person's own (or their business's), each with its
// look; changing one in place; deleting one after choosing where its entries go (Lainnya or
// Pemasukan Lain first); and "+ New category", up to Yosan's limit. Yosan's refusals (a
// name taken, a built-in's name, the limit) are said in the person's language.
import { Pencil, Plus, Trash2 } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/lib/api'
import { categoriesFor } from '@/lib/categories'
import {
  addCustomCategory,
  changeCustomCategory,
  customCategories,
  deleteCustomCategory,
  type CustomCategory,
  type NewCategory,
} from '@/lib/customCategories'
import { failureMessage } from '@/lib/failure'
import CategoryIcon from '@/components/CategoryIcon.vue'
import CategoryEditor from './CategoryEditor.vue'

const KNOWN_PROBLEMS = ['name_taken', 'built_in_name', 'too_many_categories', 'bad_name']

const props = defineProps<{ businessId: string | null }>()
const { t } = useI18n()
const editingId = ref('') // 'new' while adding one
const deletingId = ref('')
const moveTo = ref('')
const isSaving = ref(false)
const problem = ref('')
const isFull = computed(() => customCategories.list.length >= customCategories.maxCustom)
const deleting = computed(() => customCategories.list.find((each) => each.category_id === deletingId.value))
const moveChoices = computed(() =>
  deleting.value ? categoriesFor(deleting.value.direction).filter((name) => name !== deleting.value?.name) : [],
)

function said(error: unknown): string {
  const reason = error instanceof ApiError ? String(error.body.status ?? error.reason) : ''
  return KNOWN_PROBLEMS.includes(reason) ? t(`categories.problems.${reason}`) : failureMessage(error)
}

function open(id: string): void {
  editingId.value = id
  deletingId.value = ''
  problem.value = ''
}

async function run(work: () => Promise<unknown>): Promise<void> {
  isSaving.value = true
  problem.value = ''
  try {
    await work()
    editingId.value = ''
    deletingId.value = ''
  } catch (error) {
    problem.value = said(error)
  } finally {
    isSaving.value = false
  }
}

function save(category: CustomCategory | undefined, fields: NewCategory): Promise<void> {
  if (!category) return run(() => addCustomCategory(props.businessId, fields))
  const { name, colour, icon } = fields
  return run(() => changeCustomCategory(props.businessId, category.category_id, { name, colour, icon }))
}

function askToDelete(category: CustomCategory): void {
  open('')
  deletingId.value = category.category_id
  moveTo.value = categoriesFor(category.direction).at(-1) ?? '' // the catch-all first
}
</script>

<template>
  <section class="card flex flex-col gap-3 rounded-3xl px-4 py-4 md:px-6" data-test="category-manager">
    <div class="flex items-baseline justify-between gap-3">
      <h2 class="m-0 text-[17px] font-bold">{{ $t('categories.title') }}</h2>
      <span class="text-[13px] text-muted">{{
        $t('categories.count', { n: customCategories.list.length, max: customCategories.maxCustom })
      }}</span>
    </div>
    <p v-if="!customCategories.list.length" class="m-0 text-sm text-muted">{{ $t('categories.none') }}</p>
    <ul class="m-0 flex list-none flex-col p-0">
      <li v-for="category in customCategories.list" :key="category.category_id" class="border-b border-line py-2.5">
        <CategoryEditor
          v-if="editingId === category.category_id"
          :editing="category"
          :is-saving="isSaving"
          :problem="problem"
          @save="(fields) => save(category, fields)"
          @cancel="open('')"
        />
        <div v-else class="flex items-center gap-3">
          <CategoryIcon :category="category.name" size="sm" />
          <span class="flex min-w-0 flex-1 flex-col">
            <span class="truncate font-semibold">{{ category.name }}</span>
            <span class="text-[13px] text-muted">{{ $t(`common.${category.direction}`) }}</span>
          </span>
          <button
            type="button"
            class="grid size-9 place-items-center rounded-xl text-muted hover:bg-sunk"
            :aria-label="$t('categories.edit', { name: category.name })"
            @click="open(category.category_id)"
          >
            <Pencil class="size-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            class="grid size-9 place-items-center rounded-xl text-neg hover:bg-sunk"
            :aria-label="$t('categories.delete', { name: category.name })"
            data-test="delete-category"
            @click="askToDelete(category)"
          >
            <Trash2 class="size-4" aria-hidden="true" />
          </button>
        </div>
        <form
          v-if="deletingId === category.category_id"
          class="mt-2.5 flex flex-wrap items-center gap-2.5 rounded-2xl bg-sunk p-3"
          data-test="delete-category-form"
          @submit.prevent="run(() => deleteCustomCategory(businessId, category.category_id, moveTo))"
        >
          <label class="flex items-center gap-2 text-sm">
            {{ $t('categories.moveTo') }}
            <select v-model="moveTo" class="field h-9 px-2 text-sm">
              <option v-for="choice in moveChoices" :key="choice" :value="choice">{{ choice }}</option>
            </select>
          </label>
          <button class="btn btn-danger h-9 rounded-xl px-3" :disabled="isSaving">
            {{ $t('categories.confirmDelete') }}
          </button>
          <button type="button" class="btn btn-quiet h-9 rounded-xl px-3" @click="deletingId = ''">
            {{ $t('common.cancel') }}
          </button>
          <p v-if="problem" class="m-0 w-full text-sm text-neg" role="alert">{{ problem }}</p>
        </form>
      </li>
    </ul>
    <CategoryEditor
      v-if="editingId === 'new'"
      :is-saving="isSaving"
      :problem="problem"
      @save="(fields) => save(undefined, fields)"
      @cancel="open('')"
    />
    <button
      v-else-if="!isFull"
      type="button"
      class="flex h-10 w-fit items-center gap-1.5 font-semibold text-brand-ink"
      data-test="new-category"
      @click="open('new')"
    >
      <Plus class="size-4" aria-hidden="true" />{{ $t('categories.new') }}
    </button>
  </section>
</template>
