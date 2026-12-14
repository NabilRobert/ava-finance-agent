<script setup lang="ts">
// The holding drawer's fields (board AsetDrawer): its name, its kind (only kinds its unit
// allows, as the unit never changes), the unit shown but fixed, then the purchase price,
// currency and date and the yearly rate (HoldingExtras).
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { kindsForUnit, type ChangeForm, type FieldErrors } from '@/lib/holdingForm'
import HoldingExtras from './HoldingExtras.vue'
import FieldProblem from '@/components/FieldProblem.vue'
import PickerMenu from '@/components/PickerMenu.vue'

const props = defineProps<{ unit: string; home: string; errors: FieldErrors; disabled?: boolean }>()
const form = defineModel<ChangeForm>({ required: true })
const { t } = useI18n()
const kinds = computed(() =>
  kindsForUnit(props.unit, props.home).map((value) => ({ value, label: t(`assets.kinds.${value}`) })),
)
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
        <PickerMenu
          v-model="form.kind"
          :options="kinds"
          :label="$t('assets.drawer.kindIs', { kind: $t(`assets.kinds.${form.kind}`) })"
        />
      </div>
      <label class="flex min-w-0 flex-col gap-1.5">
        <span class="field-label">{{ $t('assets.form.unit') }}</span>
        <input :value="$t(`assets.units.${unit}`)" class="field h-[46px] min-w-0 bg-sunk text-muted" disabled />
      </label>
    </div>
    <HoldingExtras :model-value="form" :kind="form.kind" :errors="errors" :disabled="disabled" />
  </div>
</template>
