<script setup lang="ts">
// Assets on the Account page (boards AccountAsetOff, AccountAsetOn, DesktopAccountAsetOn,
// AsetOff, AsetDelete1–4; D51, D57). Off: what it is and "read & switch on". On: since when
// and where it was switched on, with the notice's version, "Buka Aset" and "Matikan".
// Switching off asks keep or delete; keep switches off at once, delete walks the steps.
// While a deletion waits, its date and the undo come first. The state is shared (lib), so a
// phone's and a desktop's placement of this section show the same thing. While on, the
// person's own asset kinds (D61) follow, in D60's category manager given the kinds' adapter,
// then whether each of Yosan's own owned kinds counts as liquid for them (D103).
import { CircleCheck, Gem, PowerOff, Trash2 } from 'lucide-vue-next'
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { assetKindList } from '@/lib/assetKindList'
import { assetsState, chooseAssets, fetchDeletion, fetchWorth } from '@/lib/assets'
import { useBusyAction } from '@/lib/busyAction'
import { chooseFixedKindLiquidity, customKinds, fixedKindName, refreshCustomKinds } from '@/lib/customKinds'
import type { HoldingKind } from '@/lib/holdingKinds'
import { GRACE_DAYS } from '@/lib/deletion'
import { DELETE_STEPS, cancelDeletion, deletionState, scheduleDeletion } from '@/lib/holdingDeletion'
import type { Currency } from '@/lib/money'
import { dayWithYear, localIsoDate } from '@/lib/month'
import { mainChat, type MainChat } from '@/lib/person'
import { session } from '@/lib/session'
import PendingDeletionCard from '@/components/account/PendingDeletionCard.vue'
import CategoryManager from '@/components/categories/CategoryManager.vue'
import KindLiquidityList, { type KindLiquidityRow } from './KindLiquidityList.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import StatusToast from '@/components/ui/StatusToast.vue'

// Loaded when first opened, so the page itself loads less.
const AssetsOptIn = defineAsyncComponent(() => import('./AssetsOptIn.vue'))
const AssetsOffSheet = defineAsyncComponent(() => import('./AssetsOffSheet.vue'))
const AssetsDeleteSheet = defineAsyncComponent(() => import('./AssetsDeleteSheet.vue'))

type Sheet = 'notice' | 'off' | 'delete' | null

const { t, locale } = useI18n()
const sheet = ref<Sheet>(null)
const { isBusy, problem, run } = useBusyAction()
const done = ref('') // "Aset mati…", after keeping
const net = ref<number | null>(null)
const choice = computed(() => assetsState.choice)
const kindList = assetKindList(t)
const showsKinds = computed(() => choice.value?.is_on === true && !pendingDate.value)
const liquidity = useBusyAction()
const liquidityRows = computed<KindLiquidityRow[]>(() =>
  customKinds.fixed.owned.map((kind) => ({
    kind,
    label: fixedKindName(kind, customKinds.list, t),
    isLiquid: customKinds.fixedLiquid[kind] === true,
  })),
)

function chooseLiquidity(kind: HoldingKind, isLiquid: boolean): void {
  void liquidity.run(() => chooseFixedKindLiquidity(kind, isLiquid))
}
const currency = computed<Currency>(() => session.me?.home_currency ?? 'IDR')
const pendingDate = computed(() => {
  const after = deletionState.facts?.delete_after
  return after ? dayWithYear(localIsoDate(new Date(after)), locale.value) : ''
})
// Telegram gets a reminder the day before. Yosan never writes first on WhatsApp, so there it
// comes with the reply to a message from that day (D119). With no chat there is none.
const REMINDER: Record<MainChat, string> = {
  telegram: 'assets.delete.scheduledReminder',
  whatsapp: 'assets.delete.scheduledReminderWhatsapp',
}
const scheduledNote = computed(() => {
  const note = t('assets.delete.scheduledNote', { n: deletionState.facts?.count ?? 0, date: pendingDate.value ?? '' })
  const chat = mainChat(session.me)
  return chat ? `${note} ${t(REMINDER[chat])}` : note
})
const since = computed(() => {
  const chosen = choice.value
  if (!chosen?.chosen_at || !chosen.channel) return ''
  const date = dayWithYear(localIsoDate(new Date(chosen.chosen_at)), locale.value)
  const channel = t(`assets.account.channels.${chosen.channel}`)
  return t('assets.account.since', { date, channel, version: chosen.notice_version })
})

watch(
  showsKinds,
  (shows) => {
    if (shows) void refreshCustomKinds()
  },
  { immediate: true },
)

async function keep(): Promise<void> {
  const chosen = choice.value
  if (!chosen) return
  await run(async () => {
    await chooseAssets(false, chosen.notice_version)
    sheet.value = null
    done.value = t('assets.off.switchedOff')
  })
}

// The steps need the deletion's facts: when they can't load, the off sheet stays and says so.
// The net worth is only a figure on a step, so the steps go on without it. A problem left
// from an earlier try (the deletion's state is shared) isn't this try's.
async function startDeleting(): Promise<void> {
  deletionState.problem = ''
  await run(async () => {
    const [worth, facts] = await Promise.all([fetchWorth().catch(() => null), fetchDeletion()])
    deletionState.facts = facts
    net.value = worth?.net ?? null
    sheet.value = 'delete'
  })
}

async function confirmDelete(): Promise<void> {
  if (await scheduleDeletion()) sheet.value = null
}
</script>

<template>
  <div class="flex flex-col gap-3.5">
    <PendingDeletionCard
      v-if="pendingDate"
      :kicker="$t('assets.delete.kicker', { n: DELETE_STEPS, total: DELETE_STEPS })"
      :title="$t('assets.delete.scheduledTitle', { date: pendingDate })"
      :note="scheduledNote"
      :undo-label="$t('assets.delete.undo')"
      undo-test="undo-assets-deletion"
      :busy="deletionState.isBusy"
      :problem="deletionState.problem"
      data-test="assets-deletion-pending"
      @undo="cancelDeletion"
    />
    <section class="card flex flex-col gap-3 rounded-3xl p-[22px] md:p-6" data-test="assets-account">
      <div class="flex items-center gap-3">
        <span class="grid size-11 shrink-0 place-items-center rounded-full bg-sunk text-brand-ink">
          <Gem class="size-5" aria-hidden="true" />
        </span>
        <span class="flex flex-1 flex-col">
          <span class="kicker">{{ $t('assets.account.kicker') }}</span>
          <h2 class="m-0 text-[22px]">{{ $t('nav.assets') }}</h2>
        </span>
        <span
          v-if="pendingDate"
          class="chip h-auto bg-(--cat-red-tint) py-1 text-[13px] text-(--cat-red-ink)"
          data-test="assets-status"
          ><Trash2 class="size-3.5" aria-hidden="true" />{{
            $t('assets.account.deleting', { date: pendingDate })
          }}</span
        >
        <span
          v-else-if="choice?.is_on"
          class="chip h-auto bg-(--cat-teal-tint) py-1 text-[13px] text-(--cat-teal-ink)"
          data-test="assets-status"
          ><CircleCheck class="size-3.5" aria-hidden="true" />{{ $t('assets.account.on') }}</span
        >
        <span v-else class="chip h-auto bg-sunk py-1 text-[13px] text-muted" data-test="assets-status">{{
          $t('assets.account.off')
        }}</span>
      </div>
      <p v-if="pendingDate" class="m-0 text-[15px] leading-normal text-muted">
        {{ $t('assets.account.deletingNote', { days: GRACE_DAYS }) }}
      </p>
      <template v-else-if="choice?.is_on">
        <p class="m-0 text-[15px] leading-normal text-muted" data-test="assets-since">{{ since }}</p>
        <div class="flex flex-wrap gap-2.5">
          <RouterLink to="/assets" class="btn btn-sm btn-primary no-underline"
            ><Gem class="size-4" aria-hidden="true" />{{ $t('assets.account.open') }}</RouterLink
          >
          <button type="button" class="btn btn-sm btn-danger" data-test="switch-off" @click="sheet = 'off'">
            <PowerOff class="size-4" aria-hidden="true" />{{ $t('assets.account.switchOff') }}
          </button>
        </div>
      </template>
      <template v-else>
        <p class="m-0 text-[15px] leading-normal text-muted">{{ $t('assets.account.offNote') }}</p>
        <StatusToast v-if="done" :text="done" />
        <StatusToast v-else-if="deletionState.isJustUndone" :text="$t('assets.delete.undone')" />
        <button type="button" class="btn btn-sm btn-quiet w-fit" data-test="read-notice" @click="sheet = 'notice'">
          {{ $t('assets.account.read') }}
        </button>
      </template>
    </section>
    <template v-if="showsKinds">
      <ErrorState
        v-if="customKinds.hasFailed"
        :title="$t('assetKinds.loadError')"
        :note="$t('assetKinds.loadErrorNote')"
        @retry="refreshCustomKinds"
      />
      <template v-else>
        <CategoryManager :adapter="kindList" />
        <KindLiquidityList
          :rows="liquidityRows"
          :busy="liquidity.isBusy.value"
          :problem="liquidity.problem.value"
          @choose="chooseLiquidity"
        />
      </template>
    </template>
    <AssetsOptIn v-if="sheet === 'notice'" @close="sheet = null" @switched="sheet = null" />
    <AssetsOffSheet
      v-if="sheet === 'off'"
      :busy="isBusy"
      :problem="problem"
      @close="sheet = null"
      @keep="keep"
      @delete="startDeleting"
    />
    <AssetsDeleteSheet
      v-if="sheet === 'delete' && deletionState.facts"
      :facts="deletionState.facts"
      :net="net"
      :currency="currency"
      :busy="isBusy || deletionState.isBusy"
      :problem="problem || deletionState.problem"
      @close="sheet = null"
      @keep="keep"
      @confirm="confirmDelete"
    />
  </div>
</template>
