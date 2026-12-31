<script setup lang="ts">
// The people on the admin's list, newest first (boards AdminPhone, DesktopAdmin, AdminSuccess):
// their tag (or the admin's own name, marked "Anda"), user id, when they joined, and the
// agreement version they accepted, in bold accent when it's below the one Ava requires (or
// they accepted none), so it's clear who still owes it; a later correction isn't owed (D49,
// bug 117). Names stay with their owner, as the privacy notice says.
// The safety tools (D91): a blocked person is marked, a pending deletion shows its day, and
// each row's menu asks for a confirm here before `act` goes to the page. A frozen person
// (D102) is marked with the day it began; Freeze's confirm asks for the admin's reason. A test
// user is marked, and someone frozen for not paying (D160) shows since when and the day their
// account is deleted.
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import ConfirmBox from '@/components/ui/ConfirmBox.vue'
import PersonActions from '@/components/admin/PersonActions.vue'
import {
  MAX_FREEZE_REASON,
  REASONED_ACTIONS,
  TYPED_ACTIONS,
  actionsFor,
  isTheirOwnDeletion,
  owesAgreement,
  unpaidFreeze,
  type SafetyAction,
} from '@/lib/adminPeople'
import { dayWithYear, momentDay } from '@/lib/month'
import { handle } from '@/lib/person'
import type { Lang } from '@/lib/preferences'
import type { ApprovedPerson } from '@/lib/types'

const props = defineProps<{
  people: ApprovedPerson[]
  requiredVersion: number // the agreement version a person must have accepted to be let in
  graceDays: number
  blockGraceDays: number
  busyId?: string // a safety action on its way for this person
  problem?: { userId: string; message: string } | null
}>()
// reason: the admin's words, for Freeze only.
const emit = defineEmits<{ act: [userId: string, action: SafetyAction, reason?: string] }>()
const { locale, t } = useI18n()
const asking = ref<{ person: ApprovedPerson; action: SafetyAction } | null>(null)

// unpaidFreeze gives days; the person's times are moments, whose day is the reader's.
const day = (isoDate: string): string => dayWithYear(isoDate, locale.value as Lang)
const dayOf = (moment: string): string => momentDay(moment, locale.value as Lang)

function unpaidLine(person: ApprovedPerson): string {
  const days = unpaidFreeze(person)
  if (!days) return ''
  const when = day(days.frozenOn)
  if (!days.deletedOn) return t('adminPeople.unpaidSince', { when }) // held, so no day to give
  return t('adminPeople.unpaidDeletedOn', { when, deleted: day(days.deletedOn) })
}

function question(person: ApprovedPerson, action: SafetyAction): string {
  const who = person.display_name ?? person.who
  return t(`adminPeople.confirm.${action}`, { who, days: props.graceDays, blockDays: props.blockGraceDays })
}

function confirm(note: string): void {
  if (asking.value === null) return
  const { person, action } = asking.value
  emit('act', person.user_id, action, REASONED_ACTIONS.includes(action) ? note : undefined)
  asking.value = null
}
</script>

<template>
  <ul class="card m-0 flex list-none flex-col rounded-[22px] p-0" data-test="approved-people">
    <li
      v-for="person in people"
      :key="person.user_id"
      class="flex flex-col gap-0.5 border-t border-line px-4 py-3 text-[13px] text-muted first:rounded-t-[22px] first:border-t-0 last:rounded-b-[22px] md:gap-[3px] md:px-[18px] md:py-3.5"
      :data-test="`person-${person.who}`"
    >
      <span class="flex flex-wrap items-center gap-x-2">
        <span class="text-[15px] font-bold text-ink">
          {{ person.display_name ?? person.who }}
        </span>
        <span v-if="person.username" class="wraps-anywhere" data-test="approved-username">{{
          handle(person.username)
        }}</span>
        <span v-if="person.is_you" class="rounded-[10px] bg-sunk px-2 py-px text-xs font-bold">{{
          $t('admin.you')
        }}</span>
        <span
          v-if="person.status === 'blocked'"
          class="rounded-[10px] bg-neg px-2 py-px text-xs font-bold text-card"
          data-test="blocked-badge"
          >{{ $t('adminPeople.blocked') }}</span
        >
        <span
          v-if="person.frozen_at"
          class="rounded-[10px] bg-sunk px-2 py-px text-xs font-bold text-ink"
          data-test="frozen-badge"
          >{{ $t('adminPeople.frozen') }}</span
        >
        <span
          v-if="unpaidFreeze(person)"
          class="rounded-[10px] bg-(--cat-red-tint) px-2 py-px text-xs font-bold text-(--cat-red-ink)"
          data-test="unpaid-badge"
          >{{ $t('adminPeople.unpaid') }}</span
        >
        <span
          v-if="person.is_test_user"
          class="rounded-[10px] bg-(--cat-teal-tint) px-2 py-px text-xs font-bold text-(--cat-teal-ink)"
          data-test="test-user-badge"
          >{{ $t('adminPeople.testUser') }}</span
        >
        <!-- Together, so the button never wraps to the left, where its menu would open off a phone. -->
        <span class="ml-auto flex items-center gap-x-2">
          <span
            :class="{ 'font-bold text-plum-ink': owesAgreement(person, requiredVersion) }"
            data-test="agreement-version"
          >
            {{
              person.agreement_version
                ? $t('admin.agreed', { version: person.agreement_version })
                : $t('admin.notAgreed')
            }}
          </span>
          <PersonActions
            v-if="actionsFor(person).length"
            :who="person.display_name ?? person.who"
            :actions="actionsFor(person)"
            :busy="busyId === person.user_id"
            @choose="(action) => (asking = { person, action })"
          />
        </span>
      </span>
      <span class="truncate font-mono text-[11px] md:text-xs">{{ person.user_id }}</span>
      <span>
        {{ $t('admin.joined', { when: dayOf(person.joined_at) }) }}
        <template v-if="!person.has_telegram"> · {{ $t('admin.webOnly') }}</template>
      </span>
      <span v-if="person.delete_after" class="font-semibold text-neg" data-test="deleted-after">
        {{ $t('adminPeople.deletedAfter', { when: dayOf(person.delete_after) }) }}
      </span>
      <span v-if="isTheirOwnDeletion(person)" data-test="they-asked">{{ $t('adminPeople.theyAsked') }}</span>
      <span v-if="person.frozen_at" data-test="frozen-since">
        {{ $t('adminPeople.frozenSince', { when: dayOf(person.frozen_at) }) }}
        <template v-if="person.frozen_reason"> · {{ person.frozen_reason }}</template>
      </span>
      <span v-if="unpaidLine(person)" class="font-semibold text-neg" data-test="unpaid-since">
        {{ unpaidLine(person) }}
      </span>
      <ConfirmBox
        v-if="asking?.person.user_id === person.user_id"
        class="mt-2"
        :message="question(person, asking.action)"
        :confirm-label="$t(`adminPeople.actions.${asking.action}`)"
        :typed-word="TYPED_ACTIONS.includes(asking.action) ? person.who : undefined"
        :typed-label="$t('adminPeople.typeToConfirm', { word: person.who })"
        :note-label="REASONED_ACTIONS.includes(asking.action) ? $t('adminPeople.reason') : undefined"
        :note-max="MAX_FREEZE_REASON"
        :note-too-long="$t('adminPeople.reasonTooLong', { max: MAX_FREEZE_REASON })"
        @confirm="confirm"
        @cancel="asking = null"
      />
      <p v-if="problem?.userId === person.user_id" class="m-0 text-sm text-neg" role="alert">
        {{ problem.message }}
      </p>
    </li>
  </ul>
</template>
