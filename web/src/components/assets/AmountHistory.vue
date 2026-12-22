<script setup lang="ts">
// "Riwayat jumlah" (boards AsetDrawer, AsetDrawerEdit): a holding's dated amounts, newest
// first. "Jumlah baru" adds a dated row and never overwrites one (AS6); a row's pencil fixes
// a typo in place, with a note that the month's history changes too; its bin deletes it,
// asked once more. The only row can't be deleted: closing the holding is the way out. A
// row's day is between the holding's first day and today. The parent sends each change and
// passes back the new rows.
import { Pencil, Plus, Trash2 } from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { AmountRow } from '@/lib/assets'
import { monthName } from '@/lib/dates'
import { formatOwnAmount, inputFromMinor, minorFromInput } from '@/lib/holdingUnits'
import { dayWithYear, localIsoDate } from '@/lib/month'
import AmountRowForm, { type AmountDraft } from './AmountRowForm.vue'
import ConfirmBox from '@/components/ui/ConfirmBox.vue'

const NEW_ROW = 'new'

const props = defineProps<{ amounts: AmountRow[]; unit: string; addedOn: string; busy: boolean }>()
const emit = defineEmits<{
  add: [row: { on_day: string; amount_minor: number }]
  fix: [amountId: string, row: { on_day: string; amount_minor: number }]
  remove: [amountId: string]
}>()
const { t, locale } = useI18n()
const editing = ref<string | null>(null) // NEW_ROW, or the row being fixed
const confirming = ref<string | null>(null)
const draft = ref<AmountDraft>({ day: '', amount: '' })
const problem = ref('')
// Read again whenever a row opens or is saved, not once at setup: a drawer left open past
// midnight would otherwise refuse today as "after today" and keep the picker on yesterday.
const today = ref(localIsoDate())
const day = (row: AmountRow): string => dayWithYear(row.on_day, locale.value)
const fixNote = computed(() => {
  const month = draft.value.day ? monthName(locale.value, draft.value.day.slice(0, 7)) : ''
  return t('assets.amounts.fixNote', { month, add: t('assets.amounts.add') })
})

// Whatever was open closes once the parent has the new rows.
watch(
  () => props.amounts,
  () => {
    editing.value = null
    confirming.value = null
  },
)

function open(target: string, row?: AmountRow): void {
  confirming.value = null
  problem.value = ''
  today.value = localIsoDate()
  draft.value = row
    ? { day: row.on_day, amount: inputFromMinor(row.amount_minor, props.unit, locale.value) }
    : { day: today.value, amount: '' }
  editing.value = target
}

// What's wrong with the draft, in words, or '' when it can be sent.
function draftProblem(amount: number | null): string {
  const day = draft.value.day
  if (!day) return t('assets.errors.date')
  if (day > today.value) return t('assets.errors.inTheFuture')
  if (day < props.addedOn) return t('assets.errors.beforeAdded')
  return amount === null ? t('assets.errors.amount') : ''
}

function save(): void {
  const amount = minorFromInput(draft.value.amount, props.unit, locale.value)
  today.value = localIsoDate()
  problem.value = draftProblem(amount)
  if (problem.value || amount === null) return
  const row = { on_day: draft.value.day, amount_minor: amount }
  if (editing.value === NEW_ROW) emit('add', row)
  else if (editing.value) emit('fix', editing.value, row)
}
</script>

<template>
  <div class="flex flex-col gap-2.5" data-test="amount-history">
    <div class="flex items-center justify-between gap-3">
      <span class="text-[15px] font-bold">{{ $t('assets.amounts.title') }}</span>
      <button
        type="button"
        class="btn btn-sm btn-quiet h-9 px-3 text-[13px]"
        data-test="new-amount"
        @click="open(NEW_ROW)"
      >
        <Plus class="size-4" aria-hidden="true" />{{ $t('assets.amounts.add') }}
      </button>
    </div>
    <span class="text-[12.5px] leading-[1.4] text-muted">{{ $t('assets.amounts.note') }}</span>
    <AmountRowForm
      v-if="editing === NEW_ROW"
      v-model="draft"
      :title="$t('assets.amounts.add')"
      :note="$t('assets.amounts.newNote')"
      :unit="unit"
      :min-day="addedOn"
      :max-day="today"
      :busy="busy"
      :problem="problem"
      @save="save"
      @cancel="editing = null"
    />
    <ul class="m-0 flex list-none flex-col p-0">
      <li v-for="row in amounts" :key="row.amount_id" class="border-b border-line py-2 last:border-b-0">
        <AmountRowForm
          v-if="editing === row.amount_id"
          v-model="draft"
          :title="$t('assets.amounts.fixing')"
          :note="fixNote"
          :unit="unit"
          :min-day="addedOn"
          :max-day="today"
          :busy="busy"
          :problem="problem"
          @save="save"
          @cancel="editing = null"
        />
        <ConfirmBox
          v-else-if="confirming === row.amount_id"
          :message="$t('assets.amounts.confirmRemove', { day: day(row) })"
          :confirm-label="$t('assets.amounts.removeButton')"
          :busy="busy"
          @confirm="emit('remove', row.amount_id)"
          @cancel="confirming = null"
        />
        <div v-else class="flex items-center gap-1.5" data-test="amount-row">
          <span class="flex min-w-0 flex-1 flex-col">
            <span class="text-[15px] font-semibold">{{ formatOwnAmount(row.amount_minor, unit, locale) }}</span>
            <span class="text-[13px] text-muted">{{ day(row) }}</span>
          </span>
          <button
            type="button"
            class="grid size-10 place-items-center rounded-full text-muted hover:bg-sunk"
            :aria-label="$t('assets.amounts.edit', { day: day(row) })"
            data-test="fix-amount"
            @click="open(row.amount_id, row)"
          >
            <Pencil class="size-4" aria-hidden="true" />
          </button>
          <button
            v-if="amounts.length > 1"
            type="button"
            class="grid size-10 place-items-center rounded-full text-neg hover:bg-sunk"
            :aria-label="$t('assets.amounts.remove', { day: day(row) })"
            data-test="remove-amount"
            @click="confirming = row.amount_id"
          >
            <Trash2 class="size-4" aria-hidden="true" />
          </button>
        </div>
      </li>
    </ul>
  </div>
</template>
