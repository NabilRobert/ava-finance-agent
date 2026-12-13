<script setup lang="ts">
// Making or changing one of a person's own categories (D60): its name, whether it's for
// spending or income (only when new: entries are already filed by it), and its colour and
// icon from the sets Yosan lists. Yosan capitalises the name; the preview shows it as it
// will read. Used on Account (CategoryManager) and by the pickers' "+ New category".
import { Check } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { CUSTOM_ICONS, familyLook } from '@/lib/categories'
import { customCategories, type CustomCategory, type NewCategory } from '@/lib/customCategories'
import type { Entry } from '@/lib/types'
import SegmentedControl from '@/components/SegmentedControl.vue'

const FIRST_COLOUR = 'gold' // until the list arrives; Yosan's first family
const FIRST_ICON = 'tag'

const props = defineProps<{
  editing?: CustomCategory // absent: a new one
  direction?: Entry['direction'] // a new one's, when the picker already knows it
  isSaving: boolean
  problem: string
}>()
const emit = defineEmits<{ save: [fields: NewCategory]; cancel: [] }>()
const { t } = useI18n()
const name = ref(props.editing?.name ?? '')
const direction = ref<Entry['direction']>(props.editing?.direction ?? props.direction ?? 'spending')
const colour = ref(props.editing?.colour ?? customCategories.colours[0] ?? FIRST_COLOUR)
const icon = ref(props.editing?.icon ?? FIRST_ICON)
const directions = computed(() => [
  { value: 'spending' as const, label: t('common.spending') },
  { value: 'income' as const, label: t('common.income') },
])
// As Yosan will store it: each word capitalised, spaces tidied.
const tidied = computed(() =>
  name.value
    .split(/\s+/)
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase())
    .join(' '),
)

function save(): void {
  if (!tidied.value || props.isSaving) return
  emit('save', { name: tidied.value, direction: direction.value, colour: colour.value, icon: icon.value })
}
</script>

<template>
  <form class="flex flex-col gap-3" data-test="category-editor" @submit.prevent="save">
    <SegmentedControl
      v-if="!editing && !props.direction"
      v-model="direction"
      :options="directions"
      :label="$t('entries.direction')"
      stretch
      dense
    />
    <label class="flex flex-col gap-1.5">
      <span class="field-label">{{ $t('categories.name') }}</span>
      <input v-model="name" class="field h-11" maxlength="40" :placeholder="$t('categories.namePlaceholder')" />
    </label>
    <div class="flex flex-col gap-1.5">
      <span class="field-label">{{ $t('categories.colour') }}</span>
      <div class="flex flex-wrap gap-2" role="radiogroup" :aria-label="$t('categories.colour')">
        <button
          v-for="each in customCategories.colours"
          :key="each"
          type="button"
          class="grid size-9 place-items-center rounded-full border-2"
          :class="colour === each ? 'border-ink' : 'border-transparent'"
          :style="{ background: familyLook(each).swatch, color: familyLook(each).onSwatch }"
          role="radio"
          :aria-checked="colour === each"
          :aria-label="$t(`categories.colours.${each}`)"
          @click="colour = each"
        >
          <Check v-if="colour === each" class="size-4" aria-hidden="true" />
        </button>
      </div>
    </div>
    <div class="flex flex-col gap-1.5">
      <span class="field-label">{{ $t('categories.icon') }}</span>
      <div class="flex flex-wrap gap-1.5" role="radiogroup" :aria-label="$t('categories.icon')">
        <button
          v-for="each in customCategories.icons.filter((name) => CUSTOM_ICONS[name])"
          :key="each"
          type="button"
          class="grid size-10 place-items-center rounded-xl border"
          :class="icon === each ? 'border-brand bg-sunk text-brand-ink' : 'border-line text-muted'"
          role="radio"
          :aria-checked="icon === each"
          :aria-label="each"
          @click="icon = each"
        >
          <component :is="CUSTOM_ICONS[each]" class="size-[18px]" aria-hidden="true" />
        </button>
      </div>
    </div>
    <p v-if="problem" class="m-0 text-sm text-neg" role="alert">{{ problem }}</p>
    <div class="flex items-center gap-2.5">
      <button
        class="btn btn-primary h-10 rounded-[14px] px-4"
        :disabled="!tidied || isSaving"
        data-test="save-category"
      >
        {{ editing ? $t('categories.saveChange') : $t('categories.add', { name: tidied || '…' }) }}
      </button>
      <button type="button" class="btn btn-quiet h-10 rounded-[14px] px-4" @click="emit('cancel')">
        {{ $t('common.cancel') }}
      </button>
    </div>
  </form>
</template>
