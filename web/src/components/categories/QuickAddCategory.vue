<script setup lang="ts">
// "+ New category" at the end of a category picker (D60), or with an adapter "+ New kind" at
// the end of an asset kind picker (D61): a name, and one is made for the picker's side
// (the entry's direction, the holding's side), with the next colour in turn and the tag
// icon (both changed later on Account), then handed back (a category's name, a kind's id)
// so the picker takes it.
import { Plus } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { categoryList, refusalWords, type OwnListAdapter } from '@/lib/ownLists'

const QUICK_ICON = 'tag'
const FALLBACK_COLOUR = 'gold' // until the list arrives; Yosan's first family

const props = withDefaults(defineProps<{ direction: string; businessId?: string | null; adapter?: OwnListAdapter }>(), {
  businessId: null,
  adapter: undefined,
})
const emit = defineEmits<{ added: [picked: string] }>()
const { t } = useI18n()
const list = computed(() => props.adapter ?? categoryList(props.businessId, t))
const isOpen = ref(false)
const name = ref('')
const isSaving = ref(false)
const problem = ref('')
const hasRoom = computed(() => list.value.items().length < list.value.maxCustom())

function nextColour(): string {
  const colours = list.value.colours()
  return colours[list.value.items().length % Math.max(colours.length, 1)] ?? FALLBACK_COLOUR
}

async function add(): Promise<void> {
  if (!name.value.trim() || isSaving.value) return
  isSaving.value = true
  problem.value = ''
  try {
    const fields = { name: name.value, side: props.direction, colour: nextColour(), icon: QUICK_ICON }
    const added = await list.value.add(fields)
    emit('added', list.value.pick(added))
    isOpen.value = false
    name.value = ''
  } catch (error) {
    problem.value = refusalWords(error, list.value, t)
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
        :placeholder="$t(`${list.messages}.namePlaceholder`)"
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
    v-else-if="hasRoom"
    type="button"
    class="flex h-9 items-center gap-1.5 text-sm font-semibold text-brand-ink"
    data-test="quick-category-open"
    @click.stop="isOpen = true"
  >
    <Plus class="size-4" aria-hidden="true" />{{ $t(`${list.messages}.new`) }}
  </button>
</template>
