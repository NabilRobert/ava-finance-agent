<script setup lang="ts">
// "Tutup aset ini" (board AsetDrawerClose): for something sold or paid off. The holding stays
// in the history until the closing day, then leaves the total; the day starts at today and
// keeps between the holding's first day and today.
import { Archive } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { localIsoDate } from '@/lib/month'
import BusyLabel from '@/components/ui/BusyLabel.vue'

defineProps<{ name: string; addedOn: string; busy: boolean }>()
const emit = defineEmits<{ confirm: [closedOn: string]; cancel: [] }>()
// Read again before the picker opens and before closing, not once at setup: a panel left
// open past midnight would otherwise close on yesterday and keep the picker from today.
const today = ref(localIsoDate())
const pickedDay = ref<string | null>(null) // null until the person picks a day: then it's today
const closedOn = computed({
  get: () => pickedDay.value ?? today.value,
  set: (day: string) => {
    pickedDay.value = day
  },
})

function refreshToday(): void {
  today.value = localIsoDate()
}

function confirm(): void {
  refreshToday()
  emit('confirm', closedOn.value)
}
</script>

<template>
  <div class="flex flex-col gap-3 rounded-2xl border-[1.5px] border-neg bg-card p-4" data-test="close-holding">
    <span class="flex items-center gap-2 text-[15px] font-bold text-neg">
      <Archive class="size-[18px]" aria-hidden="true" />{{ $t('assets.close.title') }}
    </span>
    <span class="text-[13px] leading-[1.45] text-muted">{{ $t('assets.close.note', { name }) }}</span>
    <label class="flex flex-col gap-1.5">
      <span class="field-label">{{ $t('assets.close.date') }}</span>
      <input
        v-model="closedOn"
        type="date"
        :min="addedOn"
        :max="today"
        class="field h-[46px] bg-page"
        data-test="closed-on"
        @focus="refreshToday"
      />
    </label>
    <div class="flex gap-2.5">
      <button
        type="button"
        class="btn btn-sm flex-1 bg-neg font-bold text-card"
        :disabled="busy || !closedOn"
        :aria-busy="busy"
        data-test="confirm-close"
        @click="confirm"
      >
        <BusyLabel :busy="busy" :label="$t('assets.close.button')" :busy-label="$t('loading.saving')" />
      </button>
      <button type="button" class="btn btn-sm btn-quiet flex-1" @click="emit('cancel')">
        {{ $t('common.cancel') }}
      </button>
    </div>
  </div>
</template>
