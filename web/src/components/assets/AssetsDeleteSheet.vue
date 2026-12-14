<script setup lang="ts">
// Deleting holdings, steps 1 to 3 (boards AsetDelete1–3, D57), so people truly understand it:
// the explanation in their own numbers (DeleteStepExplain); a warning with what goes and
// "Simpan asetku" as the safe default, delete in the danger colour; then typing the word in
// their language (HAPUS, DELETE or 削除) before delete can be pressed. The progress shows
// over each step; step 4, the date and the undo, is Account's card (AssetsDeletionPending).
import { Archive, Trash2 } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { DeletionFacts } from '@/lib/assets'
import { DELETE_STEPS, isDeleteWord, monthsOfHistory } from '@/lib/holdingDeletion'
import { formatMoney, type Currency } from '@/lib/money'
import { dayWithYear, localIsoDate } from '@/lib/month'
import DeleteStepExplain from './DeleteStepExplain.vue'
import BusyLabel from '@/components/BusyLabel.vue'
import OverlayPanel from '@/components/OverlayPanel.vue'
import ProblemNote from '@/components/ProblemNote.vue'

const props = defineProps<{
  facts: DeletionFacts
  net: number | null // the net worth today, when it could be read
  currency: Currency
  busy: boolean
  problem: string
}>()
const emit = defineEmits<{ close: []; keep: []; confirm: [] }>()
const { t, locale } = useI18n()
const step = ref(1)
const typed = ref('')
const word = computed(() => t('assets.delete.word'))
const isWordRight = computed(() => isDeleteWord(typed.value, word.value))
const deleteOn = computed(() => dayWithYear(props.facts.would_delete_on, locale.value))
// "Kekayaan bersih Rp378.283.379 · 12 aset · riwayat 10 bulan"
const summary = computed(() => {
  const { count, since } = props.facts
  const parts = props.net === null ? [] : [t('assets.delete.net', { amount: formatMoney(props.net, props.currency) })]
  parts.push(t('assets.delete.count', { n: count }, count))
  if (since) {
    const months = monthsOfHistory(since, localIsoDate())
    parts.push(t('assets.delete.months', { n: months }, months))
  }
  return parts.join(' · ')
})
</script>

<template>
  <OverlayPanel :label="$t('nav.assets')" kind="dialog" @close="emit('close')">
    <div class="flex flex-col gap-4 px-5 pt-4 pb-6 md:p-7" :data-test="`delete-step-${step}`">
      <div class="flex items-center justify-between gap-3">
        <span class="text-[13px] font-semibold text-muted">{{
          $t('assets.delete.step', { n: step, total: DELETE_STEPS })
        }}</span>
        <span class="flex gap-1" aria-hidden="true">
          <span
            v-for="index in DELETE_STEPS"
            :key="index"
            class="h-1.5 w-6 rounded-full"
            :class="index <= step ? 'bg-neg' : 'bg-line'"
          />
        </span>
      </div>
      <div class="flex flex-col gap-0.5">
        <span class="kicker text-neg!">{{ $t('assets.delete.kicker', { n: step, total: DELETE_STEPS }) }}</span>
        <h2 v-if="step === 1" class="m-0 text-2xl">{{ $t('assets.delete.explainTitle') }}</h2>
        <h2 v-else-if="step === 2" class="m-0 text-2xl">{{ $t('assets.delete.warnTitle') }}</h2>
        <h2 v-else class="m-0 text-2xl">{{ $t('assets.delete.typeTitle') }}</h2>
      </div>
      <DeleteStepExplain v-if="step === 1" :facts="facts" @next="step = 2" @cancel="emit('close')" />
      <template v-else-if="step === 2">
        <div class="flex flex-col gap-1 rounded-[18px] bg-(--cat-red-tint) px-4 py-3.5 text-(--cat-red-ink)">
          <span class="text-[13px] font-bold">{{ $t('assets.delete.goesLabel') }}</span>
          <span class="text-[15px] font-semibold" data-test="delete-summary">{{ summary }}</span>
        </div>
        <p class="m-0 text-[15px] leading-normal text-muted">{{ $t('assets.delete.warnNote') }}</p>
        <div class="flex flex-col gap-2.5">
          <button type="button" class="btn btn-primary" data-test="delete-keep" @click="emit('keep')">
            <Archive class="size-[18px]" aria-hidden="true" />{{ $t('assets.off.keep') }}
          </button>
          <button type="button" class="btn btn-danger" data-test="delete-anyway" @click="step = 3">
            <Trash2 class="size-[18px]" aria-hidden="true" />{{ $t('assets.delete.deleteAnyway') }}
          </button>
        </div>
      </template>
      <template v-else>
        <p class="m-0 text-[15px] leading-normal text-muted">{{ $t('assets.delete.typeNote', { date: deleteOn }) }}</p>
        <label class="flex flex-col gap-1.5">
          <i18n-t keypath="assets.delete.typeLabel" tag="span" class="field-label" scope="global">
            <template #word
              ><b class="text-ink">{{ word }}</b></template
            >
          </i18n-t>
          <input v-model="typed" class="field bg-page" autocomplete="off" data-test="delete-word" />
        </label>
        <ProblemNote v-if="problem" :text="problem" />
        <div class="flex flex-col gap-2.5">
          <button
            type="button"
            class="btn bg-neg font-bold text-card"
            :disabled="!isWordRight || busy"
            :aria-busy="busy"
            data-test="delete-confirm"
            @click="emit('confirm')"
          >
            <Trash2 class="size-[18px]" aria-hidden="true" />
            <BusyLabel :busy="busy" :label="$t('assets.delete.button')" :busy-label="$t('loading.saving')" />
          </button>
          <button type="button" class="btn btn-quiet" @click="emit('close')">{{ $t('common.cancel') }}</button>
        </div>
      </template>
    </div>
  </OverlayPanel>
</template>
