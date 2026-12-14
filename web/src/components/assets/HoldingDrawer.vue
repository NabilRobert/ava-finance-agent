<script setup lang="ts">
// A holding, opened (boards AsetDrawer, AsetDrawerEdit, AsetDrawerClose, AsetDrawerLoading,
// AsetDrawerError, DesktopAsetDrawer): a sheet from 40px down on a phone, a 480px panel from
// the right on a desktop. Its value now and where it comes from, its fields, its dated
// amounts (a new one, a typo fixed, a row deleted) and closing it once sold or paid off.
// Changes to the amounts keep it open and tell the page to reload its totals; saving the
// fields or closing the holding hands the page a confirmation and closes it. Its kind may be
// one of the person's own (D61), named as they named it.
import { Archive, Check, X } from 'lucide-vue-next'
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  addAmount,
  changeHolding,
  closeHolding,
  deleteAmount,
  fetchHolding,
  fixAmount,
  type HoldingDetail,
  type WorthLine,
} from '@/lib/assets'
import { assetKindList } from '@/lib/assetKindList'
import { customKinds, kindName } from '@/lib/customKinds'
import { changeFormOf, checkChange, errorWords, problemOf, type ChangeForm, type FieldErrors } from '@/lib/holdingForm'
import type { Currency } from '@/lib/money'
import { dayWithYear, shortDate } from '@/lib/month'
import AmountHistory from './AmountHistory.vue'
import CloseHoldingPanel from './CloseHoldingPanel.vue'
import HoldingEditFields from './HoldingEditFields.vue'
import HoldingValue from './HoldingValue.vue'
import BusyLabel from '@/components/BusyLabel.vue'
import ErrorState from '@/components/ErrorState.vue'
import LoadingBlock from '@/components/LoadingBlock.vue'
import OverlayPanel from '@/components/OverlayPanel.vue'
import ProblemNote from '@/components/ProblemNote.vue'

const LOADING_ROWS = 3

const props = defineProps<{ line: WorthLine; home: Currency }>()
const emit = defineEmits<{ close: []; changed: []; done: [message: string] }>()
const { t, locale } = useI18n()
const detail = ref<HoldingDetail | null>(null)
const form = ref<ChangeForm | null>(null)
const hasFailed = ref(false)
const errors = ref<FieldErrors>({})
const problem = ref('')
const isBusy = ref(false)
const isClosing = ref(false)
const id = props.line.holding_id
const kindList = assetKindList(t)

function show(next: HoldingDetail): void {
  detail.value = next
  form.value = changeFormOf(next, props.home, locale.value)
  errors.value = {}
}

async function load(): Promise<void> {
  hasFailed.value = false
  try {
    show(await fetchHolding(id))
  } catch {
    hasFailed.value = true
  }
}

async function run(work: () => Promise<HoldingDetail>, after: (next: HoldingDetail) => void): Promise<void> {
  isBusy.value = true
  problem.value = ''
  try {
    const next = await work()
    show(next)
    after(next)
  } catch (error) {
    problem.value = problemOf(error).message
  } finally {
    isBusy.value = false
  }
}

const amountsChanged = (): void => emit('changed')

function save(): void {
  if (!form.value) return
  const checked = checkChange(form.value, locale.value)
  errors.value = errorWords(checked.errors)
  const change = checked.value
  if (!change) return
  void run(
    () => changeHolding(id, change),
    (next) => emit('done', t('assets.toast.changed', { name: next.name })),
  )
}

function close(closedOn: string): void {
  void run(
    () => closeHolding(id, closedOn),
    (next) => emit('done', t('assets.toast.closed', { name: next.name })),
  )
}

onMounted(load)
</script>

<template>
  <OverlayPanel :label="line.name" top="top-[40px]" width="md:w-[480px]" @close="emit('close')">
    <div class="relative flex min-h-full flex-col gap-4 px-5 pt-[22px] pb-6 md:p-7">
      <span class="absolute top-2 left-1/2 h-1 w-10 -translate-x-1/2 rounded-sm bg-(--other) md:hidden" />
      <div class="flex items-start gap-3">
        <div class="flex min-w-0 flex-1 flex-col gap-0.5">
          <span class="kicker text-plum-ink!">{{
            $t('assets.drawer.kicker', { kind: kindName(detail ?? line, customKinds.list, t) })
          }}</span>
          <h2 class="m-0 truncate text-2xl leading-tight">{{ detail?.name ?? line.name }}</h2>
          <p
            v-if="detail?.description"
            class="m-0 text-sm break-words whitespace-pre-line"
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
      <template v-if="detail && form">
        <HoldingValue :detail="detail" :currency="home" />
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
            <BusyLabel :busy="isBusy" :label="$t('assets.drawer.save')" :busy-label="$t('loading.saving')" />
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
