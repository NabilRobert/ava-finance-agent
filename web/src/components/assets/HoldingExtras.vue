<script setup lang="ts">
// The optional fields (boards AsetAdd "Opsional", AsetDrawer): the description (A6), the purchase price and its
// currency, the purchase date, and the person's own yearly rate with its −50..+50 hint. A
// priced kind (gold, silver, foreign currency) is valued at the day's price, so its rate is
// off and says why (AsetAddSaving). Shared by the Add form and the drawer.
import { computed } from 'vue'
import { LIMITS, type ExtrasForm, type FieldErrors } from '@/lib/holdingForm'
import { isPricedKind } from '@/lib/holdingKinds'
import { CURRENCY_UNITS } from '@/lib/holdingUnits'
import AmountField from './AmountField.vue'
import FieldProblem from '@/components/FieldProblem.vue'
import PickerMenu from '@/components/PickerMenu.vue'

// errors: each field's message, already in words.
const props = defineProps<{ kind: string; errors: FieldErrors; disabled?: boolean }>()
const extras = defineModel<ExtrasForm>({ required: true })
const currencies = CURRENCY_UNITS.map((unit) => ({ value: unit.code, label: unit.code }))
const isPriced = computed(() => isPricedKind(props.kind))
</script>

<template>
  <div class="grid grid-cols-2 gap-3">
    <label class="col-span-2 flex flex-col gap-1.5">
      <span class="field-label">{{ $t('assets.form.description') }}</span>
      <textarea
        v-model="extras.description"
        class="field min-h-[72px] bg-page py-2.5"
        rows="2"
        :maxlength="LIMITS.descriptionLength"
        :placeholder="$t('assets.form.descriptionPlaceholder')"
        :disabled="disabled"
        :aria-invalid="errors.description ? true : undefined"
        data-test="holding-description"
      />
      <span class="text-[12.5px] leading-[1.4] font-medium text-muted">{{ $t('assets.form.descriptionNote') }}</span>
      <FieldProblem v-if="errors.description" :text="errors.description" />
    </label>
    <AmountField
      v-model="extras.purchasePrice"
      class="col-span-2"
      :label="$t('assets.form.purchasePrice')"
      :unit="extras.purchaseCurrency"
      :problem="errors.purchasePrice"
      :disabled="disabled"
      data-test="purchase-price"
    />
    <div class="flex min-w-0 flex-col gap-1.5">
      <span class="field-label">{{ $t('assets.form.purchaseCurrency') }}</span>
      <PickerMenu
        v-model="extras.purchaseCurrency"
        :options="currencies"
        :label="$t('assets.form.purchaseCurrencyIs', { unit: extras.purchaseCurrency })"
      />
    </div>
    <label class="flex min-w-0 flex-col gap-1.5">
      <span class="field-label">{{ $t('assets.form.purchaseOn') }}</span>
      <input v-model="extras.purchaseOn" type="date" class="field h-[46px] min-w-0 bg-page" :disabled="disabled" />
      <FieldProblem v-if="errors.purchaseOn" :text="errors.purchaseOn" />
    </label>
    <label class="col-span-2 flex flex-col gap-1.5">
      <span class="field-label">{{ $t('assets.form.rate') }}</span>
      <span
        class="field flex h-[46px] items-center gap-2 bg-page focus-within:border-2 focus-within:border-brand"
        :class="errors.yearlyRate ? 'border-neg!' : ''"
      >
        <input
          v-model="extras.yearlyRate"
          class="min-w-0 flex-1 bg-transparent font-semibold focus:outline-none"
          inputmode="decimal"
          :placeholder="isPriced ? $t('assets.form.ratePriced') : undefined"
          :disabled="disabled || isPriced"
          :aria-invalid="errors.yearlyRate ? true : undefined"
          data-test="yearly-rate"
        />
        <span v-if="!isPriced" class="text-sm font-semibold text-muted">{{ $t('assets.form.perYear') }}</span>
      </span>
      <span class="text-[12.5px] leading-[1.4] font-medium text-muted">{{
        isPriced
          ? $t('assets.form.ratePricedNote', { kind: $t(`assets.kinds.${kind}`) })
          : $t('assets.form.rateNote', LIMITS)
      }}</span>
      <FieldProblem v-if="errors.yearlyRate" :text="errors.yearlyRate" />
    </label>
  </div>
</template>
