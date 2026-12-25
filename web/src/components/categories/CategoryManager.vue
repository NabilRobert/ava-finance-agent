<script setup lang="ts">
// Account's "Your categories" (D60), or with an adapter another of the person's own lists,
// such as the asset kinds (D61): each one with its look; changing one in place; deleting one
// after choosing where its things go (the catch-all first); and "+ New", up to Yosan's limit.
// Yosan's refusals (a name taken, a fixed one's name, the limit) are said in the person's
// language. Given only a business id, it is the entries' categories, as before.
import { Pencil, Plus, Trash2 } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useBusyAction } from '@/lib/busyAction'
import { categoryList, refusalWords, type OwnFields, type OwnItem, type OwnListAdapter } from '@/lib/ownLists'
import CategoryIcon from '@/components/categories/CategoryIcon.vue'
import CategoryEditor from './CategoryEditor.vue'

const props = withDefaults(defineProps<{ businessId?: string | null; adapter?: OwnListAdapter }>(), {
  businessId: null,
  adapter: undefined,
})
const { t } = useI18n()
const list = computed(() => props.adapter ?? categoryList(props.businessId, t))
const editingId = ref('') // 'new' while adding one
const deletingId = ref('')
const moveTo = ref('')
const { isBusy: isSaving, problem, run: runBusy } = useBusyAction((error) => refusalWords(error, list.value, t))
const items = computed(() => list.value.items())
const isFull = computed(() => items.value.length >= list.value.maxCustom())
const deleting = computed(() => items.value.find((each) => each.id === deletingId.value))
const moveChoices = computed(() => (deleting.value ? list.value.moveChoices(deleting.value).choices : []))
const sideNames = computed(() => new Map(list.value.sides().map((side) => [side.value, side.label])))
// The one being changed or deleted, unless it is a new one; once gone (deleted elsewhere), its
// editor or delete form goes with it, so its problem shows under the list instead.
const openId = computed(() => deletingId.value || (editingId.value === 'new' ? '' : editingId.value))
const isOpenGone = computed(() => openId.value !== '' && !items.value.some((each) => each.id === openId.value))

function open(id: string): void {
  editingId.value = id
  deletingId.value = ''
  problem.value = ''
}

// Done, it closes the editor or delete form it was started from; one opened meanwhile, for
// another item, stays open.
async function run(work: () => Promise<unknown>): Promise<void> {
  const [editedId, deletedId] = [editingId.value, deletingId.value]
  if (!(await runBusy(work))) return
  if (editingId.value === editedId) editingId.value = ''
  if (deletingId.value === deletedId) deletingId.value = ''
}

function save(item: OwnItem | undefined, fields: OwnFields): Promise<void> {
  if (!item) return run(() => list.value.add(fields))
  const { name, colour, icon, isSwitchedOn } = fields
  return run(() => list.value.change(item.id, { name, colour, icon, isSwitchedOn }))
}

function askToDelete(item: OwnItem): void {
  open('')
  deletingId.value = item.id
  moveTo.value = list.value.moveChoices(item).first
}
</script>

<template>
  <section class="card flex flex-col gap-3 rounded-3xl px-4 py-4 md:px-6" data-test="category-manager">
    <div class="flex items-baseline justify-between gap-3">
      <h2 class="m-0 text-[17px] font-bold">{{ $t(`${list.messages}.title`) }}</h2>
      <span class="text-[13px] text-muted">{{
        $t('categories.count', { n: items.length, max: list.maxCustom() })
      }}</span>
    </div>
    <p v-if="!items.length" class="m-0 text-sm text-muted">{{ $t(`${list.messages}.none`) }}</p>
    <ul class="m-0 flex list-none flex-col p-0">
      <li v-for="item in items" :key="item.id" class="border-b border-line py-2.5">
        <CategoryEditor
          v-if="editingId === item.id"
          :list="list"
          :editing="item"
          :is-saving="isSaving"
          :problem="problem"
          @save="(fields) => save(item, fields)"
          @cancel="open('')"
        />
        <div v-else class="flex items-center gap-3">
          <CategoryIcon :category="item.name" :look="list.lookOf(item)" size="sm" />
          <span class="flex min-w-0 flex-1 flex-col">
            <span class="truncate font-semibold">{{ item.name }}</span>
            <span class="text-[13px] text-muted">{{ sideNames.get(item.side) }}</span>
          </span>
          <button
            type="button"
            class="grid size-9 place-items-center rounded-xl text-muted hover:bg-sunk"
            :aria-label="$t('categories.edit', { name: item.name })"
            @click="open(item.id)"
          >
            <Pencil class="size-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            class="grid size-9 place-items-center rounded-xl text-neg hover:bg-sunk"
            :aria-label="$t('categories.delete', { name: item.name })"
            data-test="delete-category"
            @click="askToDelete(item)"
          >
            <Trash2 class="size-4" aria-hidden="true" />
          </button>
        </div>
        <form
          v-if="deletingId === item.id"
          class="mt-2.5 flex flex-wrap items-center gap-2.5 rounded-2xl bg-sunk p-3"
          data-test="delete-category-form"
          @submit.prevent="run(() => list.remove(item.id, moveTo))"
        >
          <!-- A select is as wide as its longest name (up to 40 characters): capped at the
               form's width, it shrinks rather than pushing a phone's page wider. -->
          <label class="flex max-w-full items-center gap-2 text-sm">
            {{ $t(`${list.messages}.moveTo`) }}
            <select v-model="moveTo" class="field h-9 min-w-0 px-2 text-sm">
              <option v-for="choice in moveChoices" :key="choice.value" :value="choice.value">
                {{ choice.label }}
              </option>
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
    <p v-if="problem && isOpenGone" class="m-0 text-sm text-neg" role="alert">{{ problem }}</p>
    <CategoryEditor
      v-if="editingId === 'new'"
      :list="list"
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
      <Plus class="size-4" aria-hidden="true" />{{ $t(`${list.messages}.new`) }}
    </button>
  </section>
</template>
