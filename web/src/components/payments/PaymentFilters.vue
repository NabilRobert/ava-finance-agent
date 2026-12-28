<script setup lang="ts">
// Pembayaran's filters under Semua (D136): the request's status, when its plan began or ends,
// and the chat it came by, with Reset once any is set (as on Wawasan). Laid out as Proses
// Yosan's bar (ActivityFilters): in a card on a desktop; on a phone the menus are chips that
// wrap rather than scroll, so their menus stay whole on a 360px screen. The page owns the
// values and the options; '' in each is "every".
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { PaymentChannel, PaymentStatus, PaymentTime } from '@/lib/payments'
import type { PickerOption } from '@/components/ui/PickerMenu.vue'
import PickerMenu from '@/components/ui/PickerMenu.vue'

defineProps<{
  statuses: PickerOption<PaymentStatus | ''>[]
  times: PickerOption<PaymentTime | ''>[]
  channels: PickerOption<PaymentChannel | ''>[]
  isFiltered: boolean
}>()
const status = defineModel<PaymentStatus | ''>('status', { required: true })
const when = defineModel<PaymentTime | ''>('when', { required: true })
const channel = defineModel<PaymentChannel | ''>('channel', { required: true })
const emit = defineEmits<{ reset: [] }>()
const { t } = useI18n()

// The chat menu's "every" option reads "Semua", which on its own button wouldn't say what it
// is every one of, so the button names the filter until a chat is picked.
const channelShort = computed(() => (channel.value === '' ? t('payments.filters.everyChannelShort') : undefined))
</script>

<template>
  <div
    class="flex flex-wrap items-center gap-2 text-[13px] md:card md:gap-2.5 md:rounded-[22px] md:px-[18px] md:py-4 md:text-sm"
    role="group"
    :aria-label="$t('payments.filters.label')"
    data-test="payment-filters"
  >
    <PickerMenu
      v-model="status"
      class="max-w-full"
      :options="statuses"
      :label="$t('payments.filters.status')"
      chip-on-phone
    />
    <PickerMenu v-model="when" class="max-w-full" :options="times" :label="$t('payments.filters.when')" chip-on-phone />
    <PickerMenu
      v-model="channel"
      class="max-w-full"
      :options="channels"
      :label="$t('payments.filters.channel')"
      :short="channelShort"
      chip-on-phone
    />
    <button
      v-if="isFiltered"
      type="button"
      class="w-fit text-[15px] whitespace-nowrap text-plum-ink max-md:text-[13px] md:ml-auto"
      data-test="payments-reset"
      @click="emit('reset')"
    >
      {{ $t('insights.reset') }}
    </button>
  </div>
</template>
