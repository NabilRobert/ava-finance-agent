<script setup lang="ts">
// Where to pay (D135): the amount in large text, as the payer may have to type it, then the
// bank, the account number and the account name, each copyable. Ava sends these only with an
// open, unpaid request and marks the answer no-store; the card never keeps them anywhere, and
// shows nothing at all without all three (pay_to is null then, and the page says paying isn't
// available yet). No QR: there is none until a merchant QRIS exists. Without `amount` (the
// admin's Pembayaran, D136) it shows the account alone, as every payer will see it.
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

// The amount to send, in minor units, and its currency; null: show the account alone.
const props = defineProps<{ payTo: PayTo; amount: { minor: number; currency: string } | null }>()
const { t } = useI18n()
const amountText = computed(() => (props.amount ? formatMoney(props.amount.minor, props.amount.currency) : ''))
const lines = computed<PayLine[]>(() => [
  { key: 'provider', value: props.payTo.provider, canCopy: false },
  { key: 'number', value: props.payTo.number, canCopy: true },
  { key: 'name', value: props.payTo.name, canCopy: false },
])
</script>

<template>
  <div class="flex flex-col gap-3 rounded-2xl bg-sunk p-3.5 md:p-4" data-test="pay-to">
    <span class="kicker">{{ $t('plan.payTo.title') }}</span>
    <div v-if="amount" class="flex flex-wrap items-end justify-between gap-2">
      <span class="flex flex-col">
        <span class="text-[13px] text-muted">{{ $t('plan.payTo.amount') }}</span>
        <span class="plain-figure text-[28px] leading-tight" data-test="pay-amount">{{ amountText }}</span>
      </span>
      <CopyButton
        :text="String(amount.minor)"
        :label="$t('plan.payTo.copy')"
        :copied-label="$t('plan.payTo.copied')"
        :aria-label="$t('plan.payTo.copyLabel', { what: $t('plan.payTo.amount') })"
      />
    </div>
    <p v-if="amount" class="m-0 text-[13px] text-muted">{{ $t('plan.payTo.exactAmount') }}</p>
    <dl class="m-0 flex flex-col gap-2.5">
      <!-- A dl holds only dt, dd or a div of them, so the copy button sits inside the dd. -->
      <div v-for="line in lines" :key="line.key" class="flex flex-col">
        <dt class="text-[13px] text-muted">{{ $t(`plan.payTo.${line.key}`) }}</dt>
        <dd class="m-0 flex items-center justify-between gap-3">
          <span class="min-w-0 font-semibold break-all select-all" :data-test="`pay-${line.key}`">{{
            line.value
          }}</span>
          <CopyButton
            v-if="line.canCopy"
            :text="line.value"
            :label="$t('plan.payTo.copy')"
            :copied-label="$t('plan.payTo.copied')"
            :aria-label="t('plan.payTo.copyLabel', { what: t(`plan.payTo.${line.key}`) })"
          />
        </dd>
      </div>
    </dl>
  </div>
</template>
