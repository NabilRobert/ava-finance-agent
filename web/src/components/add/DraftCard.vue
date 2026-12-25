<script setup lang="ts">
// A draft entry, saved only when the person says so (D20): Save, change it first, or
// don't save. A change (its name, amount, day, time, or category, or one of an unclear
// amount's readings) never saves: the card shows the draft as it now reads and asks again
// (draft_changes.py). A category moved here is remembered for next time once saved (D31).
// Look from the component sheet (DraftCard): the kicker in the link colour while it waits,
// the amount in the display face; Save draws its check and stamps "Tersimpan"; a draft that
// isn't saved is struck through and lifts off the page.
import QuickAddCategory from '@/components/categories/QuickAddCategory.vue'
import { ArrowUpRight, Check, Pencil, X } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { deleteJson, patchJson, postJson } from '@/lib/api'
import { isSensitiveRefusal } from '@/lib/failure'
import { goneDraftOf, goneDraftText } from '@/lib/goneDraft'
import { lookOf } from '@/lib/categories'
import { formatMoney } from '@/lib/money'
import { shortDate } from '@/lib/month'
import type { Draft, DraftChanges, Entry, SavedEntry } from '@/lib/types'
import BusyLabel from '../ui/BusyLabel.vue'
import CategoryIcon from '../categories/CategoryIcon.vue'
import OdometerAmount from '../ui/OdometerAmount.vue'
import DraftEditForm from './DraftEditForm.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'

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

const otherDirection = computed((): Entry['direction'] => (shown.value.direction === 'income' ? 'spending' : 'income'))
const otherDirectionLabel = computed(() => t(`common.${otherDirection.value}`))

// The badge's switch: Yosan re-files the draft on the other side (a category of that side).
function flipDirection(): Promise<void> {
  return change({ direction: otherDirection.value })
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
    // A new name with a card number is refused as a new entry would be (bug 124).
    showGone(error, isSensitiveRefusal(error) ? t('add.sensitive') : t('draft.notChanged'))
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
    class="card relative flex flex-col gap-3 rounded-[22px] p-5"
    :class="isStriking ? 'animate-lift-off opacity-75' : ''"
    data-test="draft"
    @animationend="leftThePage"
  >
    <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
      <span class="kicker" :class="isStamped ? '' : 'text-plum-ink!'">{{
        isStamped ? $t('draft.justSaved') : $t('draft.kicker')
      }}</span>
      <!-- Spending or income, a switch until the draft is saved: the arrow turns from ↗ to ↙
           and its circle from blush to mint (motion.css: direction-flip). -->
      <component
        :is="isStamped ? 'span' : 'button'"
        :type="isStamped ? undefined : 'button'"
        class="flex items-center gap-1.5 rounded-full text-[13px] font-semibold text-muted"
        :class="isStamped ? '' : 'pr-1 hover:text-ink'"
        :aria-label="isStamped ? undefined : $t('draft.switchTo', { direction: otherDirectionLabel })"
        data-test="direction-switch"
        @click="isStamped ? undefined : flipDirection()"
      >
        <span
          class="direction-flip grid size-[22px] place-items-center rounded-full text-ink"
          :class="shown.direction === 'income' ? 'bg-mint is-income' : 'bg-blush'"
          aria-hidden="true"
        >
          <ArrowUpRight class="size-3.5" />
        </span>
        {{ shown.direction === 'income' ? $t('common.income') : $t('common.spending') }}
      </component>
    </div>
    <div class="relative flex flex-col gap-2.5" :class="isStriking ? 'text-muted' : ''">
      <div class="flex items-center gap-3">
        <CategoryIcon :category="category || shown.category || null" />
        <!-- A container, so the amount's digits shrink to the card (OdometerAmount): in Ask's
             narrower reply column, Rp 987.654.321 at full size is wider than the card. -->
        <div class="@container flex min-w-0 flex-1 flex-col">
          <span class="truncate text-xl font-bold">{{ shown.transaction_name }}</span>
          <OdometerAmount
            v-if="shown.amount_minor != null"
            class="font-display text-[32px] leading-[1.15] whitespace-nowrap"
            :class="shown.direction === 'income' ? 'text-pos' : 'text-neg'"
            :text="`${shown.direction === 'income' ? '+' : ''}${formatMoney(shown.amount_minor, shown.currency)}`"
            data-test="draft-amount"
          />
        </div>
      </div>
      <span v-if="shown.confirm_currency" class="text-sm text-muted" data-test="implied-rupiah">{{
        $t('draft.impliedRupiah')
      }}</span>
      <div class="flex flex-wrap items-center gap-2 text-sm">
        <label
          v-if="shown.category_choices?.length && !isStamped"
          class="flex h-8 max-w-full min-w-0 items-center gap-1.5 rounded-xl px-2.5 font-bold"
          :style="{ background: lookOf(category || null).tint, color: lookOf(category || null).ink }"
        >
          <component :is="lookOf(category || null).icon" class="size-4 shrink-0" aria-hidden="true" />
          <!-- A select is as wide as its longest choice (40 characters): min-w-0 lets it shrink to the card. -->
          <select
            v-model="category"
            class="min-w-0 bg-transparent underline decoration-dashed underline-offset-4 focus:outline-none"
            :aria-label="$t('common.category')"
            data-test="category"
            @change="change({ category })"
          >
            <option v-for="choice in shown.category_choices" :key="choice" :value="choice">{{ choice }}</option>
          </select>
        </label>
        <span v-else-if="shown.category" class="flex h-8 items-center rounded-xl bg-sunk px-2.5 font-semibold">{{
          shown.category
        }}</span>
        <QuickAddCategory
          v-if="shown.category_choices?.length && !isStamped"
          :direction="shown.direction === 'income' ? 'income' : 'spending'"
          :business-id="businessId"
          @added="(name) => change({ category: (category = name) })"
        />
        <span class="flex h-8 items-center gap-1 rounded-xl bg-sunk px-2.5 font-semibold text-muted">
          {{ shown.occurred_on ? shortDate(shown.occurred_on, locale) : '' }}
          <template v-if="shown.occurred_time"
            >· <span data-test="draft-when-time">{{ shown.occurred_time }}</span></template
          >
        </span>
      </div>
      <span
        v-if="isStriking"
        class="absolute inset-x-0 top-[52%] h-[2.5px] origin-left -rotate-2 bg-ink motion-safe:animate-[strike_340ms_var(--ease-pen)_both]"
        aria-hidden="true"
      />
    </div>
    <span
      v-if="isStamped"
      class="kicker absolute top-[46px] right-5 flex -rotate-8 items-center gap-1.5 rounded-xl border-[2.5px] border-pos px-3 py-1.5 text-pos!"
      aria-hidden="true"
    >
      <Check class="size-3.5" />{{ $t('draft.stamp') }}
    </span>

    <p v-if="settled" class="m-0 text-[15px]" role="status" data-test="settled">{{ settled }}</p>
    <template v-else-if="shown.amount_minor == null">
      <span v-if="raw" class="text-sm text-muted">“{{ raw }}”</span>
      <span class="text-lg font-bold">{{ $t('draft.choose') }}</span>
      <div class="flex flex-wrap gap-2">
        <button
          v-for="choice in shown.amount_choices ?? []"
          :key="choice"
          type="button"
          class="btn btn-sm btn-quiet flex-1 border-brand text-brand-ink"
          :disabled="isSaving"
          @click="change({ amount_minor: choice })"
        >
          {{ formatMoney(choice, shown.currency) }}
        </button>
      </div>
      <button
        type="button"
        class="w-fit text-sm font-medium text-muted hover:text-ink"
        data-test="discard"
        @click="discard"
      >
        {{ $t('common.dontSave') }}
      </button>
    </template>
    <template v-else-if="!isStamped">
      <p v-if="shown.is_changed" class="m-0 text-sm text-plum-ink" role="status" data-test="changed">
        {{ $t('draft.changed') }}
      </p>
      <span class="mt-0.5 text-base font-semibold">{{ $t('draft.question') }}</span>
      <!-- On a phone Change and Don't save share a row while both fit; in Ask's narrower
           column, with larger text, Don't save wraps under Change rather than squeezing both.
           On a desktop they are equal halves under Save, as the board draws them. -->
      <div class="button-row md:grid md:grid-cols-2">
        <button
          type="button"
          class="btn btn-primary mb-1 w-full md:col-span-2"
          :class="problem ? 'yb-breathe' : ''"
          data-test="save"
          :disabled="isSaving"
          :aria-busy="isSaving"
          @click="save()"
        >
          <BusyLabel :busy="isSaving" :label="$t('common.save')" :busy-label="$t('loading.saving')">
            <Check class="size-[18px]" aria-hidden="true" />
          </BusyLabel>
        </button>
        <button type="button" class="btn btn-quiet h-11 flex-1 rounded-[14px] md:h-11" @click="isEditing = !isEditing">
          <Pencil class="size-4" aria-hidden="true" />{{ $t('common.change') }}
        </button>
        <button
          type="button"
          class="flex h-11 flex-1 items-center justify-center gap-1.5 text-[15px] font-semibold whitespace-nowrap text-muted hover:text-ink"
          data-test="discard"
          @click="discard"
        >
          <X class="size-4" aria-hidden="true" />{{ $t('common.dontSave') }}
        </button>
      </div>
    </template>
    <p
      v-if="isStamped"
      class="m-0 rounded-[14px] bg-(--cat-teal-tint) px-3.5 py-2.5 text-sm font-semibold text-(--cat-teal-ink)"
      role="status"
    >
      {{ $t('draft.savedAs', { name: shown.transaction_name }) }}
    </p>

    <DraftEditForm v-if="isEditing && !settled" :draft="shown" @change="change" @problem="problem = $event" />
    <ProblemNote v-if="problem" :text="problem" />
  </section>
</template>
