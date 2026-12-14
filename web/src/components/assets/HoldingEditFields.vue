<script setup lang="ts">
// The holding drawer's fields (board AsetDrawer): its name, its kind (only kinds its unit
// allows, as the unit never changes: the side's fixed kinds, then for a currency the
// person's own kinds of that side and "+ Jenis baru", D61), the unit shown but fixed, then
// the purchase price, currency and date and the yearly rate (HoldingExtras).
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { changeChoice, kindsForUnit, type ChangeForm, type FieldErrors } from '@/lib/holdingForm'
import { choiceOf, customKindsFor, fixedKindsFor, kindOptions, type CustomKind } from '@/lib/customKinds'
import type { HoldingSide } from '@/lib/holdingKinds'
import type { OwnListAdapter } from '@/lib/ownLists'
import HoldingExtras from './HoldingExtras.vue'
import QuickAddCategory from '@/components/categories/QuickAddCategory.vue'
import FieldProblem from '@/components/FieldProblem.vue'
import PickerMenu from '@/components/PickerMenu.vue'

const props = defineProps<{
  unit: string
  home: string
  side: HoldingSide
  customKinds: CustomKind[]
  newKind?: OwnListAdapter
  errors: FieldErrors
  disabled?: boolean
}>()
const form = defineModel<ChangeForm>({ required: true })
const { t } = useI18n()
const fitting = computed(() => kindsForUnit(props.unit, props.home))
// A custom kind is valued like `other`, so it fits wherever `other` does: any listed currency.
const takesCustom = computed(() => fitting.value.includes('other'))
const kinds = computed(() => {
  const offered = fixedKindsFor(props.side)
  const fixed = fitting.value.filter((kind) => offered.includes(kind) || kind === form.value.kind)
  return kindOptions(fixed, takesCustom.value ? customKindsFor(props.customKinds, props.side) : [], t)
})
const choice = computed<string>({
  get: () => choiceOf({ kind: form.value.kind, custom_kind_id: form.value.customKindId }),
  set: (picked) => {
    form.value = changeChoice(form.value, picked)
  },
})
const chosenLabel = computed(() => kinds.value.find((option) => option.value === choice.value)?.label ?? '')
</script>

<template>
  <div class="flex flex-col gap-3">
    <label class="flex flex-col gap-1.5">
      <span class="field-label">{{ $t('common.name') }}</span>
      <input
        v-model="form.name"
        class="field h-[46px] bg-page font-semibold"
        :disabled="disabled"
        data-test="edit-name"
      />
      <FieldProblem v-if="errors.name" :text="errors.name" />
    </label>
    <div class="grid grid-cols-2 gap-3">
      <div class="flex min-w-0 flex-col gap-1.5">
        <span class="field-label">{{ $t('assets.form.kind') }}</span>
        <PickerMenu v-model="choice" :options="kinds" :label="$t('assets.drawer.kindIs', { kind: chosenLabel })" />
      </div>
      <label class="flex min-w-0 flex-col gap-1.5">
        <span class="field-label">{{ $t('assets.form.unit') }}</span>
        <input :value="$t(`assets.units.${unit}`)" class="field h-[46px] min-w-0 bg-sunk text-muted" disabled />
      </label>
    </div>
    <QuickAddCategory
      v-if="newKind && takesCustom && !disabled"
      :direction="side"
      :adapter="newKind"
      @added="choice = $event"
    />
    <HoldingExtras :model-value="form" :kind="form.kind" :errors="errors" :disabled="disabled" />
  </div>
</template>
