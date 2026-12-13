<script setup lang="ts">
// "+ New category" at the end of a category picker (D60): a name, and the category is made
// for the entry's direction, with the next colour in turn and the tag icon (both changed
// later on Account), then handed back so the picker files the entry under it.
import { Plus } from 'lucide-vue-next'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/lib/api'
import { addCustomCategory, customCategories } from '@/lib/customCategories'
import { failureMessage } from '@/lib/failure'
import type { Entry } from '@/lib/types'

const QUICK_ICON = 'tag'
const KNOWN_PROBLEMS = ['name_taken', 'built_in_name', 'too_many_categories', 'bad_name']

const props = defineProps<{ direction: Entry['direction']; businessId: string | null }>()
const emit = defineEmits<{ added: [name: string] }>()
const { t } = useI18n()
const isOpen = ref(false)
const name = ref('')
const isSaving = ref(false)
const problem = ref('')

function nextColour(): string {
  const colours = customCategories.colours
  return colours[customCategories.list.length % Math.max(colours.length, 1)] ?? 'gold'
}

async function add(): Promise<void> {
  if (!name.value.trim() || isSaving.value) return
  isSaving.value = true
  problem.value = ''
  try {
    const fields = { name: name.value, direction: props.direction, colour: nextColour(), icon: QUICK_ICON }
    const added = await addCustomCategory(props.businessId, fields)
    emit('added', added.name)
    isOpen.value = false
    name.value = ''
  } catch (error) {
    const reason = error instanceof ApiError ? String(error.body.status ?? error.reason) : ''
    problem.value = KNOWN_PROBLEMS.includes(reason) ? t(`categories.problems.${reason}`) : failureMessage(error)
  } finally {
    isSaving.value = false
  }
}
</script>

<template>
  <!-- A block, not a form: it often sits inside one (the add form, the draft card). -->
  <div v-if="isOpen" class="flex flex-col gap-1.5" data-test="quick-category" @click.stop>
    <div class="flex items-center gap-1.5">
      <input
        v-model="name"
        class="field h-9 min-w-0 flex-1 px-2.5 text-sm"
        maxlength="40"
        :placeholder="$t('categories.namePlaceholder')"
        :aria-label="$t('categories.name')"
        @keydown.enter.prevent="add"
      />
      <button
        type="button"
        class="btn btn-primary h-9 rounded-xl px-3 text-sm"
        :disabled="!name.trim() || isSaving"
        data-test="quick-category-add"
        @click="add"
      >
        {{ $t('categories.quickSave') }}
      </button>
    </div>
    <p v-if="problem" class="m-0 text-[13px] text-neg" role="alert">{{ problem }}</p>
  </div>
  <button
    v-else-if="customCategories.list.length < customCategories.maxCustom"
    type="button"
    class="flex h-9 items-center gap-1.5 text-sm font-semibold text-brand-ink"
    data-test="quick-category-open"
    @click.stop="isOpen = true"
  >
    <Plus class="size-4" aria-hidden="true" />{{ $t('categories.new') }}
  </button>
</template>
