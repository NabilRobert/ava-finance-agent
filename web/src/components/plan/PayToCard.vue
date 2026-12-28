<script setup lang="ts">
// Where to pay (D135): the amount in large text, as the payer may have to type it, then the
// bank, the account number and the account name, each copyable. Ava sends these only with an
// open, unpaid request and marks the answer no-store; the card never keeps them anywhere, and
// shows nothing at all without all three (pay_to is null then, and the page says paying isn't
// available yet). No QR: there is none until a merchant QRIS exists.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatMoney } from '@/lib/money'
import type { PayTo } from '@/lib/plan'
import CopyButton from '../ui/CopyButton.vue'

interface PayLine {
  key: 'provider' | 'number' | 'name'
  value: string
  canCopy: boolean
}

const props = defineProps<{ payTo: PayTo; amountMinor: number; currency: string }>()
const { t } = useI18n()
const amount = computed(() => formatMoney(props.amountMinor, props.currency))
const lines = computed<PayLine[]>(() => [
  { key: 'provider', value: props.payTo.provider, canCopy: false },
  { key: 'number', value: props.payTo.number, canCopy: true },
  { key: 'name', value: props.payTo.name, canCopy: false },
])
</script>

<template>
  <div class="flex flex-col gap-3 rounded-2xl bg-sunk p-3.5 md:p-4" data-test="pay-to">
    <span class="kicker">{{ $t('plan.payTo.title') }}</span>
    <div class="flex flex-wrap items-end justify-between gap-2">
      <span class="flex flex-col">
        <span class="text-[13px] text-muted">{{ $t('plan.payTo.amount') }}</span>
        <span class="font-display text-[28px] leading-tight" data-test="pay-amount">{{ amount }}</span>
      </span>
      <CopyButton
        :text="String(amountMinor)"
        :label="$t('plan.payTo.copy')"
        :copied-label="$t('plan.payTo.copied')"
        :aria-label="$t('plan.payTo.copyLabel', { what: $t('plan.payTo.amount') })"
      />
    </div>
    <p class="m-0 text-[13px] text-muted">{{ $t('plan.payTo.exactAmount') }}</p>
    <dl class="m-0 flex flex-col gap-2.5">
      <div v-for="line in lines" :key="line.key" class="flex items-center justify-between gap-3">
        <span class="flex min-w-0 flex-col">
          <dt class="text-[13px] text-muted">{{ $t(`plan.payTo.${line.key}`) }}</dt>
          <dd class="m-0 font-semibold break-all select-all" :data-test="`pay-${line.key}`">{{ line.value }}</dd>
        </span>
        <CopyButton
          v-if="line.canCopy"
          :text="line.value"
          :label="$t('plan.payTo.copy')"
          :copied-label="$t('plan.payTo.copied')"
          :aria-label="t('plan.payTo.copyLabel', { what: t(`plan.payTo.${line.key}`) })"
        />
      </div>
    </dl>
  </div>
</template>
