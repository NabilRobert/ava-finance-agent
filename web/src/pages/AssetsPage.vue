<script setup lang="ts">
// Assets (D51–D58; boards Aset, AsetEmpty, AsetLoading, AsetError, AsetAddSuccess, DesktopAset):
// what the person owns and owes, valued by Yosan. While assets are off, the page offers to
// switch them on and opens the notice. Once on: loading, an error with a retry, the empty
// page's three ways to start, or the overview. "Tambah" sits at the header's right (the
// shell's PAGE_ACTIONS); a holding just added rises in, highlighted, with a confirmation.
// The Google Sheet's card (D62) sits with the holdings it shows, while assets are on: under
// the net worth on a phone, beside the lists on a wide screen, and under the ways to start
// on the empty page (a decision of 2026-12-17; it was on Account).
import { Plus } from 'lucide-vue-next'
import { computed, defineAsyncComponent, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { assetsState, loadAssetsChoice, type HoldingDetail, type WorthLine } from '@/lib/assets'
import { useAssetsPage } from '@/lib/assetsPage'
import { refreshCustomKinds } from '@/lib/customKinds'
import { formatOwnAmount } from '@/lib/holdingUnits'
import { formatMoney } from '@/lib/money'
import { PAGE_ACTIONS } from '@/lib/pages'
import { useToast } from '@/lib/toast'
import AssetsEmpty from '@/components/assets/AssetsEmpty.vue'
import AssetsLoading from '@/components/assets/AssetsLoading.vue'
import AssetsOffer from '@/components/assets/AssetsOffer.vue'
import AssetsOverview from '@/components/assets/AssetsOverview.vue'
import NetWorthCard from '@/components/assets/NetWorthCard.vue'
import ErrorState from '@/components/ErrorState.vue'
import StatusToast from '@/components/StatusToast.vue'
import SheetCard from '@/components/sheet/SheetCard.vue'

// Loaded when first opened, so the page itself loads less.
const AddHoldingSheet = defineAsyncComponent(() => import('@/components/assets/AddHoldingSheet.vue'))
const AssetsOptIn = defineAsyncComponent(() => import('@/components/assets/AssetsOptIn.vue'))
const HoldingDrawer = defineAsyncComponent(() => import('@/components/assets/HoldingDrawer.vue'))

const { t, locale } = useI18n()
const { worth, history, hasFailed, load } = useAssetsPage()
const { toast, show } = useToast()
const isOn = computed(() => assetsState.choice?.is_on === true)
const isOff = computed(() => assetsState.choice?.is_on === false)
const isAdding = ref(false)
const isReading = ref(false)
const opened = ref<WorthLine | null>(null)
const newId = ref<string | null>(null)
const hasChoiceFailed = ref(false) // whether assets are on couldn't be read

async function added(holding: HoldingDetail): Promise<void> {
  isAdding.value = false
  newId.value = holding.holding_id
  await load()
  const amount = formatOwnAmount(holding.amounts[0]?.amount_minor ?? 0, holding.unit, locale.value)
  const value = holding.line?.value
  const note =
    value === null || value === undefined
      ? amount
      : t('assets.toast.savedNote', { amount, value: formatMoney(value, worth.value?.home_currency) })
  show(t('assets.toast.saved', { name: holding.name }), note)
}

async function done(message: string): Promise<void> {
  opened.value = null
  await load()
  show(message)
}

// Opened while off, the notice opens at once; switching on there loads the page (the watch).
async function start(): Promise<void> {
  if (!assetsState.choice) await loadAssetsChoice()
  hasChoiceFailed.value = assetsState.choice === null
  isReading.value = isOff.value
}

onMounted(start)
// The person's own kinds (D61) load beside the figures, for the Add sheet's and the drawer's
// pickers; the rows and the breakdown name them from the worth itself.
watch(
  isOn,
  (on) => {
    if (!on) return
    void load()
    void refreshCustomKinds()
  },
  { immediate: true },
)
</script>

<template>
  <div>
    <Teleport v-if="isOn" defer :to="`#${PAGE_ACTIONS}`">
      <button
        type="button"
        class="btn btn-plum h-10 rounded-[14px] px-3.5 text-sm md:h-12 md:rounded-2xl md:px-5 md:text-[15px]"
        data-test="add-holding"
        @click="isAdding = true"
      >
        <Plus class="size-[18px]" aria-hidden="true" />
        <span class="md:hidden">{{ $t('assets.add') }}</span
        ><span class="max-md:hidden">{{ $t('assets.addLong') }}</span>
      </button>
    </Teleport>
    <AssetsOffer v-if="isOff" @read="isReading = true" />
    <ErrorState
      v-else-if="hasFailed || hasChoiceFailed"
      :title="$t('assets.error.title')"
      :note="$t('assets.error.note')"
      @retry="hasChoiceFailed ? start() : load()"
    />
    <AssetsLoading v-else-if="!worth || !history" />
    <div v-else-if="!worth.lines.length" class="flex flex-col gap-4 md:gap-6">
      <NetWorthCard
        :day="worth.day"
        :net="0"
        :owned="0"
        :owed="0"
        :excluded="0"
        :currency="worth.home_currency"
        :empty-note="$t('assets.card.empty')"
      />
      <AssetsEmpty @add="isAdding = true" />
      <SheetCard />
    </div>
    <AssetsOverview v-else :worth="worth" :history="history" :new-id="newId" @open="opened = $event">
      <template #beside><SheetCard /></template>
    </AssetsOverview>
    <div
      v-if="toast"
      class="fixed inset-x-5 bottom-[104px] z-20 md:inset-x-auto md:right-12 md:bottom-10 md:w-[420px]"
      data-test="assets-toast"
    >
      <StatusToast :text="toast.text" :note="toast.note" />
    </div>
    <AddHoldingSheet
      v-if="isAdding && worth"
      :home="worth.home_currency"
      :lines="worth.lines"
      @close="isAdding = false"
      @saved="added"
    />
    <HoldingDrawer
      v-if="opened && worth"
      :line="opened"
      :home="worth.home_currency"
      @close="opened = null"
      @changed="load"
      @done="done"
    />
    <AssetsOptIn v-if="isReading" @close="isReading = false" @switched="isReading = false" />
  </div>
</template>
