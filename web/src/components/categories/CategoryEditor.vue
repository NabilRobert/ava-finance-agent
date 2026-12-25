<script setup lang="ts">
// Making or changing one of a person's own categories (D60) or asset kinds (D61): its name,
// its side (spending or income, owned or owed; only when new, as things are already filed by
// it), its colour and icon from the sets Yosan lists, and the list's own yes/no when its
// adapter asks one for that side (an owned asset kind: liquid, D95). Yosan capitalises the
// name; the preview shows it as it will read. Used by CategoryManager, for whichever list its
// adapter is.
import { Check } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { familyLook } from '@/lib/categories'
import type { OwnFields, OwnItem, OwnListAdapter } from '@/lib/ownLists'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'
import ToggleSwitch from '@/components/ui/ToggleSwitch.vue'

const FIRST_COLOUR = 'gold' // until the list arrives; Yosan's first family
const FIRST_ICON = 'tag'

const props = defineProps<{
  list: OwnListAdapter
  editing?: OwnItem // absent: a new one
  side?: string // a new one's, when the picker already knows it
  isSaving: boolean
  problem: string
}>()
const emit = defineEmits<{ save: [fields: OwnFields]; cancel: [] }>()
const sides = computed(() => props.list.sides())
const name = ref(props.editing?.name ?? '')
const side = ref(props.editing?.side ?? props.side ?? sides.value[0]?.value ?? '')
const colour = ref(props.editing?.colour ?? props.list.colours()[0] ?? FIRST_COLOUR)
const icon = ref(props.editing?.icon ?? FIRST_ICON)
const asked = computed(() => props.list.switchFor?.(side.value) ?? null)
// A new one's switch follows its name (D108) until the person flips it; an untouched one
// sends no answer, so Yosan's default decides. One being changed shows its answer.
const isSwitchTouched = ref(props.editing !== undefined)
const chosenSwitch = ref(props.editing?.isSwitchedOn ?? false)
// As Yosan will store it: each word capitalised, spaces tidied.
const tidied = computed(() =>
  name.value
    .split(/\s+/)
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase())
    .join(' '),
)
const isSwitchedOn = computed({
  get: () => (isSwitchTouched.value ? chosenSwitch.value : (asked.value?.startsOnFor?.(tidied.value) ?? false)),
  set: (next: boolean) => {
    isSwitchTouched.value = true
    chosenSwitch.value = next
  },
})

function save(): void {
  if (!tidied.value || props.isSaving) return
  emit('save', {
    name: tidied.value,
    side: side.value,
    colour: colour.value,
    icon: icon.value,
    isSwitchedOn: asked.value && isSwitchTouched.value ? isSwitchedOn.value : undefined,
  })
}
</script>

<template>
  <form class="flex flex-col gap-3" data-test="category-editor" @submit.prevent="save">
    <SegmentedControl
      v-if="!editing && !props.side"
      v-model="side"
      :options="sides"
      :label="list.sideLabel()"
      stretch
      dense
    />
    <label class="flex flex-col gap-1.5">
      <span class="field-label">{{ $t('categories.name') }}</span>
      <input v-model="name" class="field h-11" maxlength="40" :placeholder="$t(`${list.messages}.namePlaceholder`)" />
    </label>
    <div v-if="asked" class="flex items-center justify-between gap-3" data-test="own-switch">
      <span class="flex flex-col gap-0.5">
        <span class="field-label">{{ asked.label }}</span>
        <span class="text-[13px] text-muted">{{ asked.note }}</span>
      </span>
      <ToggleSwitch v-model="isSwitchedOn" :label="asked.label" />
    </div>
    <div class="flex flex-col gap-1.5">
      <span class="field-label">{{ $t('categories.colour') }}</span>
      <div class="flex flex-wrap gap-2" role="radiogroup" :aria-label="$t('categories.colour')">
        <button
          v-for="each in list.colours()"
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
          v-for="each in list.icons()"
          :key="each.name"
          type="button"
          class="grid size-10 place-items-center rounded-xl border"
          :class="icon === each.name ? 'border-brand bg-sunk text-brand-ink' : 'border-line text-muted'"
          role="radio"
          :aria-checked="icon === each.name"
          :aria-label="$t(`categories.icons.${each.name}`)"
          @click="icon = each.name"
        >
          <component :is="each.icon" class="size-[18px]" aria-hidden="true" />
        </button>
      </div>
    </div>
    <p v-if="problem" class="m-0 text-sm text-neg" role="alert">{{ problem }}</p>
    <div class="flex items-center gap-2.5">
      <!-- The new name rides in the button ("Add …"): a 40-character one is cut short
           rather than pushing the row past a phone's edge. -->
      <button
        class="btn btn-primary h-10 min-w-0 rounded-[14px] px-4"
        :disabled="!tidied || isSaving"
        data-test="save-category"
      >
        <span class="truncate">{{
          editing ? $t('categories.saveChange') : $t('categories.add', { name: tidied || '…' })
        }}</span>
      </button>
      <button type="button" class="btn btn-quiet h-10 shrink-0 rounded-[14px] px-4" @click="emit('cancel')">
        {{ $t('common.cancel') }}
      </button>
    </div>
  </form>
</template>
