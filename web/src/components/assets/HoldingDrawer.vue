<script setup lang="ts">
// A holding, opened (boards AsetDrawer, AsetDrawerEdit, AsetDrawerClose, AsetDrawerLoading,
// AsetDrawerError, DesktopAsetDrawer): a sheet from 40px down on a phone, a 480px panel from
// the right on a desktop. Its value now and where it comes from, its fields, its dated
// amounts (a new one, a typo fixed, a row deleted) and closing it once sold or paid off.
// Changes to the amounts keep it open and tell the page to reload its totals; saving the
// fields or closing the holding hands the page a confirmation and closes it. Its kind may be
// one of the person's own (D61), named as they named it.
import { Archive, Check } from 'lucide-vue-next'
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  addAmount,
  changeHolding,
  closeHolding,
  deleteAmount,
  fetchHolding,
  fixAmount,
  isHoldingGone,
  type HoldingDetail,
  type WorthLine,
} from '@/lib/assets'
import { assetKindList } from '@/lib/assetKindList'
import { useBusyAction } from '@/lib/busyAction'
import { customKinds, kindName } from '@/lib/customKinds'
import { changeFormOf, checkChange, errorWords, problemOf, type ChangeForm, type FieldErrors } from '@/lib/holdingForm'
import type { Currency } from '@/lib/money'
import { dayWithYear, shortDate } from '@/lib/month'
import AmountHistory from './AmountHistory.vue'
import CloseHoldingPanel from './CloseHoldingPanel.vue'
import HoldingEditFields from './HoldingEditFields.vue'
import HoldingLiquidChoice from './HoldingLiquidChoice.vue'
import HoldingValue from './HoldingValue.vue'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import DrawerHead from '@/components/ui/DrawerHead.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import OverlayPanel from '@/components/ui/OverlayPanel.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'

const LOADING_ROWS = 3

const props = defineProps<{ line: WorthLine; home: Currency }>()
const emit = defineEmits<{ close: []; changed: []; done: [message: string] }>()
const { t, locale } = useI18n()
const detail = ref<HoldingDetail | null>(null)
const form = ref<ChangeForm | null>(null)
const loaded = ref<ChangeForm | null>(null) // the fields as filled, so only what changed is sent
const hasFailed = ref(false)
const isGone = ref(false) // deleted or switched off elsewhere: no retry, the page reloads
const errors = ref<FieldErrors>({})
const { isBusy, problem, run: runBusy } = useBusyAction((error) => problemOf(error).message)
const isClosing = ref(false)
const id = props.line.holding_id
const kindList = assetKindList(t)

function show(next: HoldingDetail): void {
  detail.value = next
  form.value = changeFormOf(next, props.home, locale.value)
  loaded.value = changeFormOf(next, props.home, locale.value)
  errors.value = {}
}

async function load(): Promise<void> {
  hasFailed.value = false
  try {
    show(await fetchHolding(id))
  } catch (error) {
    isGone.value = isHoldingGone(error)
    hasFailed.value = !isGone.value
    if (isGone.value) emit('changed')
  }
}

async function run(work: () => Promise<HoldingDetail>, after: (next: HoldingDetail) => void): Promise<void> {
  await runBusy(async () => after(await work()))
}

// The amounts and the value change; the fields keep what is being typed in them, unsaved.
function amountsChanged(next: HoldingDetail): void {
  detail.value = next
  emit('changed')
}

// Saved or closed: the drawer shows the holding as Yosan now has it, and the page says so.
function finish(next: HoldingDetail, toastKey: string): void {
  show(next)
  emit('done', t(toastKey, { name: next.name }))
}

function save(): void {
  if (!form.value || !loaded.value) return
  const checked = checkChange(form.value, loaded.value, locale.value)
  errors.value = errorWords(checked.errors)
  const change = checked.value
  if (!change) return
  void run(
    () => changeHolding(id, change),
    (next) => finish(next, 'assets.toast.changed'),
  )
}

function close(closedOn: string): void {
  void run(
    () => closeHolding(id, closedOn),
    (next) => finish(next, 'assets.toast.closed'),
  )
}

onMounted(load)
</script>

<template>
  <OverlayPanel :label="line.name" top="top-[40px]" width="md:w-[480px]" @close="emit('close')">
    <div class="relative flex min-h-full flex-col gap-4 px-5 pt-[22px] pb-6 md:p-7">
      <DrawerHead
        :kicker="$t('assets.drawer.kicker', { kind: kindName(detail ?? line, customKinds.list, t) })"
        :title="detail?.name ?? line.name"
        @close="emit('close')"
      >
        <p
          v-if="detail?.description"
          class="m-0 text-sm wraps-anywhere whitespace-pre-line"
          data-test="holding-description-text"
        >
          {{ detail.description }}
        </p>
        <span v-if="detail" class="text-[13px] text-muted" data-test="holding-times">{{
          $t('assets.drawer.times', {
            added: dayWithYear(detail.added_on, locale),
            changed: shortDate(detail.changed_on, locale),
          })
        }}</span>
      </DrawerHead>
      <template v-if="detail && form">
        <HoldingValue :detail="detail" :currency="home" />
        <HoldingLiquidChoice
          v-if="detail.side === 'owned' && detail.line"
          :is-liquid="detail.line.is_liquid"
          :is-chosen="detail.is_liquid_chosen !== null"
          :busy="isBusy"
          @choose="(isLiquid) => run(() => changeHolding(id, { is_liquid: isLiquid }), amountsChanged)"
        />
        <HoldingEditFields
          v-if="!isClosing"
          v-model="form"
          :unit="detail.unit"
          :home="home"
          :side="detail.side"
          :custom-kinds="customKinds.list"
          :new-kind="kindList"
          :errors="errors"
        />
        <AmountHistory
          :amounts="detail.amounts"
          :unit="detail.unit"
          :added-on="detail.added_on"
          :busy="isBusy"
          @add="(row) => run(() => addAmount(id, row), amountsChanged)"
          @fix="(amountId, row) => run(() => fixAmount(id, amountId, row), amountsChanged)"
          @remove="(amountId) => run(() => deleteAmount(id, amountId), amountsChanged)"
        />
        <ProblemNote v-if="problem" :text="problem" />
        <CloseHoldingPanel
          v-if="isClosing"
          :name="detail.name"
          :added-on="detail.added_on"
          :busy="isBusy"
          @confirm="close"
          @cancel="isClosing = false"
        />
        <div v-else class="mt-auto flex flex-col gap-2.5">
          <button type="button" class="btn btn-primary" :disabled="isBusy" data-test="save-holding" @click="save">
            <Check class="size-[17px]" aria-hidden="true" />
            <BusyLabel :busy="isBusy" :label="$t('edit.save')" :busy-label="$t('loading.saving')" />
          </button>
          <div class="mt-1 flex items-center justify-between">
            <button
              type="button"
              class="-ml-1 flex h-10 items-center gap-2 px-1 text-[15px] font-semibold text-neg"
              data-test="start-close"
              @click="isClosing = true"
            >
              <Archive class="size-4" aria-hidden="true" />{{ $t('assets.close.title') }}
            </button>
            <button type="button" class="text-sm font-semibold text-muted" @click="emit('close')">
              {{ $t('common.cancel') }}
            </button>
          </div>
        </div>
      </template>
      <ProblemNote v-else-if="isGone" :text="$t('assets.drawer.gone')" data-test="holding-gone" />
      <ErrorState
        v-else-if="hasFailed"
        :title="$t('assets.drawer.error')"
        :note="$t('assets.drawer.errorNote')"
        @retry="load"
      />
      <div v-else class="flex flex-col gap-3">
        <span class="text-sm text-muted" role="status">{{ $t('assets.drawer.loading') }}</span>
        <LoadingBlock kind="rows" :rows="LOADING_ROWS" />
      </div>
    </div>
  </OverlayPanel>
</template>
