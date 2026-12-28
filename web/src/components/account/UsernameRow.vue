<script setup lang="ts">
// The Yosan username on Account (D144): the person's name and "Change", which opens the same
// box and live check as the username screen (UsernameField, useUsernameCheck), with how many
// changes are left in the 30 days as the row's note. Loaded on its own, like the other rows,
// so the rest of Account shows even if Ava is slow. Ava counts the limit; the row only says
// what Ava answered. Too many tries (the web's 30 a minute) shows in the field and keeps the
// typed name; only a thrown error means Ava is away, and then the box stays open to retry.
// A long name shortens with an ellipsis, never the button: with larger text on a phone the
// row's control takes its own line, and must stay inside it.
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { fullDate } from '@/lib/dates'
import { failureMessage } from '@/lib/failure'
import { useUsernameCheck } from '@/lib/useUsernameCheck'
import {
  loadUsername,
  saveUsername,
  USERNAME_CHANGE_WINDOW_DAYS,
  type SavedName,
  type UsernameState,
} from '@/lib/usernames'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import UsernameField from '@/components/ui/UsernameField.vue'
import SettingRow from './SettingRow.vue'

const emit = defineEmits<{ saved: [username: string] }>()
const { t, locale } = useI18n()
const state = ref<UsernameState | null>(null)
const name = ref('')
const isOpen = ref(false)
const isSaving = ref(false)
const problem = ref('')
const { checked, isChecking, showRefusal } = useUsernameCheck(name)

const hasName = computed(() => Boolean(state.value?.username))
// Setting the first name isn't a change, so only a set name can run out of changes.
const canChange = computed(() => !hasName.value || (state.value?.changes_left ?? 0) > 0)
const limitNote = computed(() => {
  const current = state.value
  if (!current || !current.username) return undefined
  if (current.next_change_on) {
    return t('account.username.backOn', { day: fullDate(locale.value, current.next_change_on) })
  }
  const left = current.changes_left
  return t('account.username.changesLeft', { n: left, days: USERNAME_CHANGE_WINDOW_DAYS }, left)
})

function open(): void {
  if (!state.value) return
  name.value = state.value.username ?? state.value.suggestion
  problem.value = ''
  isOpen.value = true
}

function cancel(): void {
  isOpen.value = false
  problem.value = ''
}

// A set name uses a change, so the count is read again; if that read fails, the row
// counts the change itself rather than show the old number.
async function afterSet(saved: SavedName, before: UsernameState): Promise<void> {
  try {
    state.value = await loadUsername()
  } catch {
    const used = before.username ? 1 : 0
    state.value = { ...before, username: saved.username, changes_left: Math.max(before.changes_left - used, 0) }
  }
}

async function handle(saved: SavedName, before: UsernameState): Promise<void> {
  if (showRefusal(saved)) return
  if (saved.outcome === 'change_limit') {
    state.value = { ...before, changes_left: 0, next_change_on: saved.next_change_on }
  } else if (saved.outcome === 'set') {
    await afterSet(saved, before)
  }
  isOpen.value = false
  if (saved.outcome === 'set' && saved.username) emit('saved', saved.username)
}

async function save(): Promise<void> {
  const before = state.value
  if (!before) return
  isSaving.value = true
  problem.value = ''
  try {
    await handle(await saveUsername(name.value), before)
  } catch (error) {
    problem.value = failureMessage(error)
  } finally {
    isSaving.value = false
  }
}

onMounted(async () => {
  try {
    state.value = await loadUsername()
  } catch (error) {
    problem.value = failureMessage(error)
  }
})
</script>

<template>
  <SettingRow :label="$t('account.username.label')" :note="limitNote" phone-note data-test="username-row">
    <span v-if="state && !isOpen" class="flex min-w-0 max-w-full items-center gap-2.5">
      <span class="min-w-0 truncate text-[15px] font-semibold" data-test="username-current">{{
        state.username ?? $t('account.username.notSet')
      }}</span>
      <button
        type="button"
        class="btn btn-sm btn-quiet shrink-0"
        :disabled="!canChange"
        data-test="username-change"
        @click="open"
      >
        {{ hasName ? $t('account.username.change') : $t('account.username.choose') }}
      </button>
    </span>
    <template #below>
      <form v-if="isOpen" class="flex flex-col gap-3 pt-1" data-test="username-change-form" @submit.prevent="save">
        <UsernameField v-model="name" :checked="checked" :is-checking="isChecking" :disabled="isSaving" />
        <span class="flex flex-wrap items-center gap-3">
          <button
            type="submit"
            class="btn btn-sm btn-primary"
            :disabled="isSaving || name === ''"
            data-test="username-change-save"
          >
            <BusyLabel :busy="isSaving" :label="$t('account.username.save')" :busy-label="$t('username.saving')" />
          </button>
          <button type="button" class="text-[14px] text-muted" data-test="username-change-cancel" @click="cancel">
            {{ $t('account.cancel') }}
          </button>
        </span>
      </form>
      <span v-if="problem" class="text-sm text-neg" role="alert" data-test="username-row-problem">{{ problem }}</span>
    </template>
  </SettingRow>
</template>
