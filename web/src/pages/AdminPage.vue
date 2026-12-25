<script setup lang="ts">
// The admin console (D23; boards AdminPhone, DesktopAdmin and their states): how much is
// waiting on the brand card, the approval queue by kind with "approve all", and the people
// already approved with the agreement version each accepted. On a desktop the left column
// adds the graders and the right one Proses Yosan's last 7 days, linking to it. Only the
// admin's Telegram account can open it; the server checks that, not this page. The people
// list carries blocked people too, filterable, with each row's safety tools (D91).
import { Activity as ActivityIcon, Check, Clock } from 'lucide-vue-next'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { WEEK_HOURS, loadActivity, type Activity } from '@/lib/activity'
import {
  PEOPLE_FILTERS,
  isShown,
  loadBlockedCount,
  removeFromBlockedList,
  sendAction,
  type PeopleFilter,
  type SafetyAction,
} from '@/lib/adminPeople'
import { APPROVAL_KINDS, useApprovals, type ApprovalKind } from '@/lib/approvals'
import { failureMessage } from '@/lib/failure'
import { isPhoneScreen } from '@/lib/screen'
import { session } from '@/lib/session'
import ActivityStats from '@/components/admin/ActivityStats.vue'
import ApprovedPeople from '@/components/admin/ApprovedPeople.vue'
import BlockedList from '@/components/admin/BlockedList.vue'
import GraderRates from '@/components/admin/GraderRates.vue'
import PendingHero from '@/components/admin/PendingHero.vue'
import ApprovalList from '@/components/admin/ApprovalList.vue'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'

const EMPTY_KEYS: Record<ApprovalKind, string> = {
  people: 'admin.emptyPeople',
  businesses: 'admin.emptyBusinesses',
  members: 'admin.emptyMembers',
}

const emit = defineEmits<{ decided: [] }>()
const { t } = useI18n()
const approvals = useApprovals(() => emit('decided'))
const { waiting, approved, lists, pendingCount, busyPath, failed, newId, celebrateKey } = approvals
const kind = ref<ApprovalKind>('people')
const problem = ref('')
const activity = ref<Activity | null>(null) // the last 7 days, shown on a desktop only
const kinds = computed(() =>
  APPROVAL_KINDS.map((value) => ({
    value,
    label: waiting.value ? `${t(`admin.${value}`)} ${lists.value[value].length}` : t(`admin.${value}`),
  })),
)
const shown = computed(() => lists.value[kind.value])
const summary = computed(() =>
  t('admin.pendingSummary', {
    people: lists.value.people.length,
    businesses: lists.value.businesses.length,
    members: lists.value.members.length,
  }),
)
const peopleFilter = ref<PeopleFilter>('all')
const peopleFilters = computed(() =>
  PEOPLE_FILTERS.map((value) => ({ value, label: t(`adminPeople.filters.${value}`) })),
)
const shownPeople = computed(() => (approved.value?.people ?? []).filter((p) => isShown(p, peopleFilter.value)))
const actingOn = ref('') // the person a safety action is on its way for
const actionProblem = ref<{ userId: string; message: string } | null>(null)

// One safety action, then the list again, so the row shows what Ava now holds.
async function act(userId: string, action: SafetyAction, reason?: string): Promise<void> {
  actingOn.value = userId
  actionProblem.value = null
  try {
    await sendAction(userId, action, reason)
    await approvals.load()
  } catch (error) {
    actionProblem.value = { userId, message: failureMessage(error) }
  } finally {
    actingOn.value = ''
  }
}
const blocked = ref({ count: null as number | null, busy: false, removed: null as number | null, problem: '' })

async function loadBlocked(): Promise<void> {
  try {
    blocked.value.count = await loadBlockedCount()
  } catch (error) {
    blocked.value.problem = failureMessage(error)
  }
}

async function removeBlocked(identifier: string): Promise<void> {
  blocked.value = { ...blocked.value, busy: true, removed: null, problem: '' }
  try {
    blocked.value.removed = await removeFromBlockedList(identifier)
    await loadBlocked()
  } catch (error) {
    blocked.value.problem = failureMessage(error)
  } finally {
    blocked.value.busy = false
  }
}
// The admin's own account can be waiting too: they still review everyone else (D23).
const isSelfWaiting = computed(() => session.me?.status === 'pending')

async function load(): Promise<void> {
  problem.value = ''
  try {
    await approvals.load()
  } catch (error) {
    problem.value = failureMessage(error)
  }
}

// Proses Yosan's week only where it shows: a phone's design leaves it to its own page.
async function loadWeek(): Promise<void> {
  if (isPhoneScreen()) return
  try {
    activity.value = await loadActivity({ hours: WEEK_HOURS, kind: '', onlyProblems: false })
  } catch {
    activity.value = null // the dashboard's week is extra; the queue still works without it
  }
}

onMounted(() => Promise.all([load(), loadWeek(), loadBlocked()]))
</script>

<template>
  <ErrorState v-if="problem && !waiting" :title="$t('admin.error')" :note="problem" @retry="load" />
  <div
    v-else
    class="grid grid-cols-1 items-start gap-[18px] md:gap-7 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] xl:gap-8"
  >
    <div class="flex flex-col gap-[18px] md:gap-7">
      <p
        v-if="isSelfWaiting"
        class="card m-0 flex items-start gap-2.5 rounded-[18px] border-[1.5px] border-plum px-3.5 py-3 text-sm leading-[1.45]"
        role="status"
      >
        <Clock class="mt-px size-5 shrink-0 text-plum" aria-hidden="true" />{{ $t('admin.selfWaiting') }}
      </p>
      <PendingHero :count="pendingCount" :summary="summary" :celebrate-key="celebrateKey" />
      <section class="flex flex-col gap-2.5 md:gap-3.5">
        <h2 class="m-0 text-[21px] md:text-[22px]">{{ $t('admin.queue') }}</h2>
        <LoadingBlock v-if="!waiting" kind="rows" :rows="3" />
        <ApprovalList
          v-else
          :items="shown"
          :busy-path="busyPath"
          :failed="failed"
          :empty-text="$t(EMPTY_KEYS[kind])"
          @decide="approvals.decide"
        >
          <template #head>
            <!-- A filter strip: on a phone with larger text its choices outgrow the screen, so
                 it scrolls inside itself; on a desktop the box steps aside (md:contents). -->
            <div class="w-full overflow-x-auto md:contents">
              <SegmentedControl
                v-model="kind"
                class="max-md:w-max max-md:min-w-full md:w-auto"
                :options="kinds"
                :label="$t('admin.queue')"
                stretch
              />
            </div>
            <button
              v-if="shown.length"
              class="flex items-center gap-1.5 text-[15px] font-bold whitespace-nowrap text-plum-ink md:ml-auto md:text-sm"
              :disabled="Boolean(busyPath)"
              data-test="approve-all"
              @click="approvals.approveAll(shown)"
            >
              <BusyLabel
                :busy="busyPath === 'all'"
                :label="$t('admin.approveAll', { n: shown.length })"
                :busy-label="$t('loading.approving')"
              >
                <Check class="size-4" aria-hidden="true" />
              </BusyLabel>
            </button>
          </template>
        </ApprovalList>
      </section>
      <GraderRates v-if="activity" class="max-md:hidden" :rates="activity.summary.grades" />
    </div>
    <div class="flex flex-col gap-[18px] md:gap-7">
      <section v-if="activity" class="flex flex-col gap-3.5 max-md:hidden" data-test="admin-week">
        <div class="flex items-baseline justify-between gap-3">
          <h2 class="m-0 text-[22px]">{{ $t('admin.week') }}</h2>
          <RouterLink to="/admin/activity" class="text-sm font-semibold">{{ $t('common.viewAll') }}</RouterLink>
        </div>
        <ActivityStats :activity="activity" :window-label="$t('activity.hours.week')">
          <RouterLink
            to="/admin/activity"
            class="flex flex-col justify-between gap-3 rounded-[18px] bg-brand p-3.5 text-sm font-bold text-on-brand no-underline"
          >
            <ActivityIcon class="size-5 text-gold" aria-hidden="true" />{{ $t('admin.weekLink') }}
          </RouterLink>
        </ActivityStats>
      </section>
      <section class="flex flex-col gap-2.5 md:gap-3.5">
        <h2 class="m-0 text-[21px] md:text-[22px]">
          {{ approved ? $t('adminPeople.heading', { n: approved.people.length }) : $t('admin.approvedLoading') }}
        </h2>
        <LoadingBlock v-if="!approved" kind="rows" :rows="4" />
        <p v-else-if="!approved.people.length" class="m-0 text-muted">{{ $t('admin.noneApproved') }}</p>
        <template v-else>
          <div class="overflow-x-auto md:contents">
            <SegmentedControl
              v-model="peopleFilter"
              class="max-md:w-max max-md:min-w-full"
              :options="peopleFilters"
              :label="$t('adminPeople.filter')"
              stretch
            />
          </div>
          <p v-if="!shownPeople.length" class="m-0 text-muted" data-test="none-shown">
            {{ $t('adminPeople.noneShown') }}
          </p>
          <ApprovedPeople
            v-else
            :people="shownPeople"
            :required-version="approved.required_version"
            :new-id="newId"
            :grace-days="approved.grace_days"
            :block-grace-days="approved.block_grace_days"
            :busy-id="actingOn"
            :problem="actionProblem"
            @act="act"
          />
        </template>
      </section>
      <BlockedList
        :count="blocked.count"
        :busy="blocked.busy"
        :removed="blocked.removed"
        :problem="blocked.problem"
        @remove="removeBlocked"
      />
    </div>
  </div>
</template>
