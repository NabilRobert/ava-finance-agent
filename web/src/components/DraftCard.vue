<script setup lang="ts">
// A draft entry, saved only when the person says so (D20): Save, change it first, or
// don't save. A change (its name, amount, day, time, or category, or one of an unclear
// amount's readings) never saves: the card shows the draft as it now reads and asks again
// (draft_changes.py). A category moved here is remembered for next time once saved (D31).
// Motion from the design: written in with a pen nib, Save is a stamp with a check drawn,
// and a draft that isn't saved is struck through and lifts off the page.
import { ArrowDownLeft, ArrowUpRight, Check, Pencil, X } from 'lucide-vue-next'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { deleteJson, patchJson, postJson } from '@/lib/api'
import { goneDraftOf, goneDraftText } from '@/lib/goneDraft'
import { colorOf } from '@/lib/categories'
import { formatMoney } from '@/lib/money'
import { shortDate } from '@/lib/month'
import type { Draft, DraftChanges, SavedEntry } from '@/lib/types'
import BusyLabel from './BusyLabel.vue'
import DraftEditForm from './DraftEditForm.vue'

const STAMP_MS = 260 // long enough to see the check drawn before the row moves on
// Strike (340ms) then lift-off (360ms); a background tab pauses animations, so the card
// also goes after this long even if its animation never reports the end.
const LEAVE_MS = 900

// raw: what the person wrote, quoted when Ava has to ask which amount they meant.
// presetCategory: picked on the form; sent on Save like a category moved here.
const props = defineProps<{ draft: Draft; businessId: string | null; raw?: string; presetCategory?: string }>()
const emit = defineEmits<{ saved: [entry: SavedEntry]; closed: [] }>()
const { t, locale } = useI18n()
const shown = ref<Draft>({ ...props.draft }) // the draft as it reads now, changes included
const isEditing = ref(false)
const category = ref(props.presetCategory || props.draft.category || '')
const problem = ref('')
const settled = ref('') // saved or turned down already, elsewhere (D37): nothing left to do here
const isSaving = ref(false)
const isStamped = ref(false)
const isStriking = ref(false)

function showGone(error: unknown, otherwise: string): void {
  const gone = goneDraftOf(error)
  if (gone?.outcome) settled.value = goneDraftText(gone)
  else problem.value = gone ? t('draft.gone') : otherwise
}

// Saves the draft as shown. A category picked on the form (presetCategory) goes with it.
async function save(): Promise<void> {
  problem.value = ''
  isSaving.value = true
  try {
    const presetCategory = category.value && category.value !== shown.value.category ? category.value : undefined
    const body = { category: presetCategory, business_id: props.businessId }
    const saved = await postJson<SavedEntry>(`/api/entries/drafts/${props.draft.draft_id}/confirm`, body)
    isStamped.value = true
    setTimeout(() => emit('saved', saved), STAMP_MS)
  } catch (error) {
    showGone(error, t('draft.notSaved'))
  } finally {
    isSaving.value = false
  }
}

async function change(changes: DraftChanges): Promise<void> {
  problem.value = ''
  if (!Object.keys(changes).length) {
    isEditing.value = false
    return
  }
  try {
    const body = { ...changes, business_id: props.businessId }
    shown.value = await patchJson<Draft>(`/api/entries/drafts/${props.draft.draft_id}`, body)
    category.value = shown.value.category ?? ''
    isEditing.value = false
  } catch (error) {
    showGone(error, t('draft.notChanged'))
  }
}

// Struck through, so it's clear what happened; the card goes once it has lifted off. Ava
// answers first: a draft saved elsewhere meanwhile says so rather than "not saved".
async function discard(): Promise<void> {
  try {
    await deleteJson(`/api/entries/drafts/${props.draft.draft_id}`, { business_id: props.businessId })
  } catch (error) {
    const gone = goneDraftOf(error)
    if (gone?.outcome === 'saved') {
      settled.value = goneDraftText(gone)
      return
    }
  }
  isStriking.value = true
  setTimeout(close, LEAVE_MS)
}

let isClosed = false
function close(): void {
  if (isClosed) return
  isClosed = true
  emit('closed')
}

function leftThePage(event: AnimationEvent): void {
  if (event.target === event.currentTarget && isStriking.value) close()
}
</script>

<template>
  <section
    class="flex flex-col gap-3.5 rounded-xs border border-line bg-card p-5 shadow-[0_6px_20px_rgb(6_24_32/0.08)]"
    :class="isStriking ? 'animate-lift-off' : ''"
    data-test="draft"
    @animationend="leftThePage"
  >
    <span class="kicker">{{ $t('draft.kicker') }}</span>
    <div class="relative flex flex-col gap-1">
      <div class="relative flex animate-ink flex-col gap-1">
        <span class="flex items-center gap-2 text-[15px] text-muted">
          <span
            class="grid size-[22px] place-items-center rounded-full text-[#0d2b38]"
            :class="shown.direction === 'income' ? 'bg-mint' : 'bg-blush'"
          >
            <ArrowDownLeft v-if="shown.direction === 'income'" class="size-3.5" aria-hidden="true" />
            <ArrowUpRight v-else class="size-3.5" aria-hidden="true" />
          </span>
          {{ shown.direction === 'income' ? $t('common.income') : $t('common.spending') }}
        </span>
        <span class="text-2xl font-semibold">{{ shown.transaction_name }}</span>
        <span
          v-if="shown.amount_minor != null"
          class="text-[34px] leading-tight font-semibold tracking-[-0.01em] md:text-[38px]"
        >
          {{ formatMoney(shown.amount_minor, shown.currency) }}
        </span>
        <span v-if="shown.confirm_currency" class="text-[15px] text-muted" data-test="implied-rupiah">{{
          $t('draft.impliedRupiah')
        }}</span>
        <span class="pen-nib" />
      </div>
      <span
        v-if="isStriking"
        class="absolute inset-x-0 top-1/2 h-0.5 origin-left bg-ink motion-safe:animate-[strike_340ms_var(--ease-pen)_both]"
        aria-hidden="true"
      />
      <span class="flex flex-wrap items-center gap-2 text-[15px] text-muted">
        <label v-if="shown.category_choices?.length" class="flex items-center gap-1.5">
          <span class="size-2 rounded-xs" :style="{ background: colorOf(category || null) }" />
          <select
            v-model="category"
            class="bg-transparent text-ink underline decoration-dashed underline-offset-4"
            :aria-label="$t('common.category')"
            data-test="category"
            @change="change({ category })"
          >
            <option v-for="choice in shown.category_choices" :key="choice" :value="choice">{{ choice }}</option>
          </select>
        </label>
        <span v-else-if="shown.category">{{ shown.category }}</span>
        · {{ shown.occurred_on ? shortDate(shown.occurred_on, locale) : '' }}
        <span v-if="shown.occurred_time" data-test="draft-when-time">{{ shown.occurred_time }}</span>
      </span>
    </div>

    <p v-if="settled" class="m-0 text-[17px]" role="status" data-test="settled">{{ settled }}</p>
    <template v-else-if="shown.amount_minor == null">
      <span v-if="raw" class="text-[15px] text-muted">“{{ raw }}”</span>
      <span class="text-xl font-semibold">{{ $t('draft.choose') }}</span>
      <div class="flex gap-2">
        <button
          v-for="choice in shown.amount_choices ?? []"
          :key="choice"
          class="btn h-[46px] flex-1 border border-brand-ink text-brand-ink not-disabled:hover:bg-sunk"
          :disabled="isSaving"
          @click="change({ amount_minor: choice })"
        >
          {{ formatMoney(choice, shown.currency) }}
        </button>
      </div>
      <button class="w-fit text-[15px] text-muted hover:text-ink" data-test="discard" @click="discard">
        {{ $t('common.dontSave') }}
      </button>
    </template>
    <template v-else>
      <p v-if="shown.is_changed" class="m-0 text-[15px] text-plum-ink" role="status" data-test="changed">
        {{ $t('draft.changed') }}
      </p>
      <span class="text-[17px] md:hidden">{{ $t('draft.question') }}</span>
      <div class="grid grid-cols-2 gap-2 md:flex md:flex-wrap md:items-center">
        <button
          class="btn btn-primary col-span-2 h-12 md:h-11"
          data-test="save"
          :disabled="isSaving || isStamped"
          :aria-busy="isSaving"
          @click="save()"
        >
          <BusyLabel :busy="isSaving" :label="$t('common.save')" :busy-label="$t('loading.saving')">
            <svg
              v-if="isStamped"
              viewBox="0 0 24 24"
              class="size-[18px]"
              fill="none"
              stroke="currentColor"
              stroke-width="2.4"
              aria-hidden="true"
            >
              <path
                d="M20 6 9 17l-5-5"
                stroke-dasharray="30"
                class="motion-safe:animate-[check-draw_220ms_var(--ease-pen)_both]"
              />
            </svg>
            <Check v-else class="size-[18px]" aria-hidden="true" />
          </BusyLabel>
        </button>
        <button class="btn btn-quiet max-md:h-[46px] max-md:text-[15px]" @click="isEditing = !isEditing">
          <Pencil class="size-4" aria-hidden="true" />{{ $t('common.change') }}
        </button>
        <button
          class="btn h-[46px] text-[15px] text-muted hover:text-ink md:h-auto md:basis-full md:justify-start md:px-0"
          data-test="discard"
          @click="discard"
        >
          <X class="size-4 md:hidden" aria-hidden="true" />{{ $t('common.dontSave') }}
        </button>
      </div>
    </template>

    <DraftEditForm v-if="isEditing && !settled" :draft="shown" @change="change" @problem="problem = $event" />
    <p v-if="problem" class="m-0 text-neg" role="alert">{{ problem }}</p>
  </section>
</template>
