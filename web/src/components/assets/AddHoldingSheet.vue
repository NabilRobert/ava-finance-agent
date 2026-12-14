<script setup lang="ts">
// "Tambah aset" (boards AsetAdd, AsetAddError, AsetAddSaving, DesktopAsetAdd): a sheet on a
// phone, a 500px panel from the right on a desktop. Owned or owed, the kind, the name, the
// unit and the amount; then, folded, the purchase price, date and yearly rate. Each field
// says what's wrong under it, with a count at the top; Yosan's own refusals land on the
// field they are about. A gold, silver or currency amount shows the latest price it will be
// valued at, when the page already has one. The kinds are the side's fixed ones, then the
// person's own (D61), then "+ Jenis baru".
import { Check, X } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { addHolding, type HoldingDetail, type WorthLine } from '@/lib/assets'
import { assetKindList } from '@/lib/assetKindList'
import { choiceOf, customKinds, customKindsFor, fixedKindsFor, kindOptions } from '@/lib/customKinds'
import {
  checkNewHolding,
  emptyForm,
  errorWords,
  problemOf,
  withChoice,
  withSide,
  type FieldErrors,
  type HoldingForm,
} from '@/lib/holdingForm'
import { HOLDING_SIDES, METAL_OF_KIND, isPricedKind, type HoldingSide } from '@/lib/holdingKinds'
import { priceText } from '@/lib/holdingLines'
import { CURRENCY_UNITS, unitsForKind } from '@/lib/holdingUnits'
import type { Currency } from '@/lib/money'
import AmountField from './AmountField.vue'
import HoldingExtras from './HoldingExtras.vue'
import KindChips from './KindChips.vue'
import BusyLabel from '@/components/BusyLabel.vue'
import FieldProblem from '@/components/FieldProblem.vue'
import OverlayPanel from '@/components/OverlayPanel.vue'
import PickerMenu from '@/components/PickerMenu.vue'
import ProblemNote from '@/components/ProblemNote.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'

const props = defineProps<{ home: Currency; lines: WorthLine[] }>()
const emit = defineEmits<{ close: []; saved: [holding: HoldingDetail] }>()
const { t, locale } = useI18n()
const form = ref<HoldingForm>(emptyForm(props.home))
const errors = ref<FieldErrors>({})
const problem = ref('') // a refusal that isn't about one field
const isSaving = ref(false)

const kindList = assetKindList(t)
const optionsFor = (side: HoldingSide) => kindOptions(fixedKindsFor(side), customKindsFor(customKinds.list, side), t)
const kindChoices = computed(() => optionsFor(form.value.side))
const kind = computed<string>({
  get: () => (form.value.kind ? choiceOf({ kind: form.value.kind, custom_kind_id: form.value.customKindId }) : ''),
  set: (picked) => {
    if (picked) form.value = withChoice(form.value, picked, props.home)
  },
})
const side = computed<HoldingSide>({
  get: () => form.value.side,
  set: (picked) => {
    form.value = withSide(
      form.value,
      picked,
      optionsFor(picked).map((option) => option.value),
    )
  },
})
const sides = computed(() => HOLDING_SIDES.map((value) => ({ value, label: t(`assets.sides.${value}`) })))
const units = computed(() => {
  const metal = form.value.kind ? METAL_OF_KIND[form.value.kind] : undefined
  const codes = unitsForKind(form.value.kind, props.home, metal)
  return codes.map((code) => ({ value: code, label: t(`assets.units.${code}`) }))
})
const unitsHint = computed(() => CURRENCY_UNITS.map((unit) => unit.code).join(', '))
const isPriced = computed(() => isPricedKind(form.value.kind))
// "Dinilai Rp1.642.350/g · 14 Des, 12:00 · goldprice.dev", from a holding in the same unit.
const amountNote = computed(() => {
  const priced = isPriced.value ? props.lines.find((line) => line.unit === form.value.unit && line.price) : undefined
  if (!priced) return t('assets.form.valueNote')
  return t('assets.form.pricedNote', { price: priceText(priced, t, locale.value, props.home) })
})
const errorCount = computed(() => Object.keys(errors.value).length)

async function save(): Promise<void> {
  const checked = checkNewHolding(form.value, locale.value)
  errors.value = errorWords(checked.errors)
  problem.value = ''
  if (!checked.value) return
  isSaving.value = true
  try {
    emit('saved', await addHolding(checked.value))
  } catch (error) {
    const found = problemOf(error)
    if (found.field) errors.value = { [found.field]: found.message }
    else problem.value = found.message
  } finally {
    isSaving.value = false
  }
}
</script>

<template>
  <OverlayPanel :label="$t('assets.form.title')" top="top-[34px]" width="md:w-[500px]" @close="emit('close')">
    <form class="relative flex min-h-full flex-col gap-4 px-5 pt-[22px] pb-6 md:p-7" novalidate @submit.prevent="save">
      <span class="absolute top-2 left-1/2 h-1 w-10 -translate-x-1/2 rounded-sm bg-(--other) md:hidden" />
      <div class="flex items-start gap-3">
        <div class="flex min-w-0 flex-1 flex-col gap-0.5">
          <span class="kicker text-plum-ink!">{{ $t('assets.form.kicker') }}</span>
          <h2 class="m-0 text-2xl leading-tight">{{ $t('assets.form.title') }}</h2>
          <span class="text-[13px] text-muted">{{ $t('assets.form.unitsHint', { units: unitsHint }) }}</span>
        </div>
        <button
          type="button"
          class="grid size-11 shrink-0 place-items-center rounded-full bg-sunk text-ink"
          :aria-label="$t('edit.close')"
          @click="emit('close')"
        >
          <X class="size-5" aria-hidden="true" />
        </button>
      </div>
      <ProblemNote v-if="errorCount" :text="$t('assets.form.check', { n: errorCount }, errorCount)" />
      <ProblemNote v-if="problem" :text="problem" />
      <div class="flex flex-col gap-1.5">
        <span class="field-label">{{ $t('assets.form.side') }}</span>
        <SegmentedControl v-model="side" :options="sides" :label="$t('assets.form.side')" stretch dense />
      </div>
      <KindChips
        v-model="kind"
        :label="$t('assets.form.kind')"
        :options="kindChoices"
        :side="form.side"
        :new-kind="kindList"
        :problem="errors.kind"
      />
      <label class="flex flex-col gap-1.5">
        <span class="field-label">{{ $t('common.name') }}</span>
        <input v-model="form.name" class="field h-[46px] bg-page font-semibold" data-test="holding-name" />
        <FieldProblem v-if="errors.name" :text="errors.name" />
      </label>
      <div class="flex flex-col gap-1.5">
        <span class="field-label">{{ $t('assets.form.unit') }}</span>
        <PickerMenu
          v-model="form.unit"
          :options="units"
          :label="$t('assets.form.unitIs', { unit: $t(`assets.units.${form.unit}`) })"
        />
        <FieldProblem v-if="errors.unit" :text="errors.unit" />
      </div>
      <AmountField
        v-model="form.amount"
        :label="isPriced ? $t('assets.form.quantity') : $t('assets.form.value')"
        :unit="form.unit"
        :note="amountNote"
        :problem="errors.amount"
        data-test="holding-amount"
      />
      <details class="border-t border-line pt-3" :open="Boolean(errors.purchasePrice || errors.yearlyRate)">
        <summary class="flex cursor-pointer list-none items-center justify-between">
          <span class="text-[15px] font-bold">{{ $t('assets.form.optional') }}</span>
          <span class="text-[13px] text-muted">{{ $t('assets.form.optionalNote') }}</span>
        </summary>
        <HoldingExtras :model-value="form" class="mt-3" :kind="form.kind" :errors="errors" />
      </details>
      <div class="mt-auto flex flex-col gap-2">
        <button class="btn btn-primary" :disabled="isSaving" :aria-busy="isSaving" data-test="save-holding">
          <Check class="size-[18px]" aria-hidden="true" />
          <BusyLabel :busy="isSaving" :label="$t('assets.form.save')" :busy-label="$t('loading.saving')" />
        </button>
        <button type="button" class="self-center p-2 text-sm font-semibold text-muted" @click="emit('close')">
          {{ $t('common.cancel') }}
        </button>
      </div>
    </form>
  </OverlayPanel>
</template>
