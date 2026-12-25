<script setup lang="ts">
// Account's "Masuk & keamanan" card (board Account; D73, D74, D82): the account's email, its
// password, its Telegram, and signing out on every device. The email and password rows show
// only while email sign-in is on (`siteKey`), since a code can't be sent before then. A
// password needs an email to sign in with; removing the email takes the password too, and is
// offered only while Telegram or WhatsApp is another way in (D92). Removing a password and its "set on" date wait
// for the server (D84); Telegram can't be disconnected while it is the only chat.
import { LogOut } from 'lucide-vue-next'
import { onMounted, ref } from 'vue'
import { postJson } from '@/lib/api'
import { useBusyAction } from '@/lib/busyAction'
import { signInWays, type SignInWays } from '@/lib/emailSignin'
import { failureMessage } from '@/lib/failure'
import { handle } from '@/lib/person'
import ConfirmBox from '../ui/ConfirmBox.vue'
import ProblemNote from '../ui/ProblemNote.vue'
import EmailChange from './EmailChange.vue'
import EmailRemove from './EmailRemove.vue'
import PasswordForm from './PasswordForm.vue'
import SettingRow from './SettingRow.vue'

type Opened = 'email' | 'remove-email' | 'password' | null

defineProps<{ siteKey: string | null }>()
const emit = defineEmits<{ 'signed-out': [] }>()
const ways = ref<SignInWays | null>(null)
const loadProblem = ref('')
const opened = ref<Opened>(null)
const savedNote = ref('') // the last thing saved, said once under the card
const isConfirming = ref(false)
const { isBusy: isSigningOut, problem: signOutProblem, run } = useBusyAction()

async function load(): Promise<void> {
  try {
    ways.value = await signInWays()
  } catch (error) {
    loadProblem.value = failureMessage(error)
  }
}

function open(row: Opened): void {
  opened.value = row
  savedNote.value = ''
}

function emailSaved(email: string): void {
  if (ways.value) ways.value = { ...ways.value, email }
  opened.value = null
  savedNote.value = 'email.account.emailSaved'
}

function emailRemoved(): void {
  if (ways.value) ways.value = { ...ways.value, email: null, has_password: false }
  opened.value = null
  savedNote.value = 'email.account.emailRemoved'
}

function passwordSaved(): void {
  if (ways.value) ways.value = { ...ways.value, has_password: true }
  opened.value = null
  savedNote.value = 'email.account.passwordSaved'
}

async function signOutEverywhere(): Promise<void> {
  if (await run(() => postJson('/api/sessions/end'))) emit('signed-out')
}

onMounted(load)
</script>

<template>
  <section class="card rounded-3xl px-4 pt-4 pb-1 md:px-6" data-test="sign-in-security">
    <span class="text-[13px] font-semibold text-muted">{{ $t('email.account.kicker') }}</span>
    <h2 class="m-0 text-lg font-bold md:text-xl">{{ $t('email.account.title') }}</h2>
    <ProblemNote v-if="loadProblem" :text="loadProblem" class="my-3" />
    <template v-if="ways">
      <template v-if="siteKey">
        <SettingRow :label="$t('email.account.email')" :note="$t('email.account.emailWhy')" wraps data-test="email-row">
          <template #aside>
            <span class="text-[14px] wraps-anywhere text-muted md:truncate">{{
              ways.email ?? $t('email.account.noEmail')
            }}</span>
          </template>
          <button
            v-if="opened !== 'email'"
            type="button"
            class="btn btn-quiet h-10 rounded-[14px] text-[13px]"
            @click="open('email')"
          >
            {{ $t(ways.email ? 'email.account.changeEmail' : 'email.account.addEmail') }}
          </button>
          <button
            v-if="ways.email && ways.can_remove_email && opened === null"
            type="button"
            class="btn btn-quiet h-10 rounded-[14px] text-[13px]"
            data-test="remove-email"
            @click="open('remove-email')"
          >
            {{ $t('email.account.removeEmail') }}
          </button>
          <template #below>
            <EmailChange
              v-if="opened === 'email'"
              :site-key="siteKey"
              :notice-version="ways.email_notice_version"
              @saved="emailSaved"
              @cancel="open(null)"
            />
            <EmailRemove v-if="opened === 'remove-email'" @removed="emailRemoved" @cancel="open(null)" />
          </template>
        </SettingRow>
        <SettingRow
          :label="$t('email.account.password')"
          :note="ways.email ? undefined : $t('email.account.needEmail')"
          phone-note
          data-test="password-row"
        >
          <template #aside>
            <span class="text-[14px] text-muted">{{
              $t(ways.has_password ? 'email.account.passwordSet' : 'email.account.passwordNone')
            }}</span>
          </template>
          <button
            v-if="ways.email && opened !== 'password'"
            type="button"
            class="btn btn-quiet h-10 rounded-[14px] text-[13px]"
            @click="open('password')"
          >
            {{ $t(ways.has_password ? 'email.account.change' : 'email.account.setPassword') }}
          </button>
          <template #below>
            <PasswordForm
              v-if="opened === 'password'"
              :min-length="ways.password_min_length"
              @saved="passwordSaved"
              @cancel="open(null)"
            />
          </template>
        </SettingRow>
      </template>
      <SettingRow
        :label="$t('email.account.telegram')"
        :note="ways.has_telegram ? $t('email.account.onlyChat') : undefined"
        phone-note
        data-test="telegram-row"
      >
        <template #aside>
          <span class="text-[14px] text-muted">{{
            ways.has_telegram
              ? [$t('email.account.connected'), handle(ways.username)].filter(Boolean).join(' · ')
              : $t('email.account.notConnected')
          }}</span>
        </template>
      </SettingRow>
    </template>
    <SettingRow :label="$t('email.account.signOutAll')" :note="$t('email.account.signOutAllNote')" phone-note>
      <button
        v-if="!isConfirming"
        type="button"
        class="btn btn-danger h-10 rounded-[14px] text-[13px]"
        data-test="sign-out-all"
        :aria-label="$t('email.account.signOutAll')"
        @click="isConfirming = true"
      >
        <LogOut class="size-4" aria-hidden="true" />
      </button>
      <template #below>
        <ConfirmBox
          v-if="isConfirming"
          :message="$t('email.account.signOutAllConfirm')"
          :confirm-label="$t('email.account.signOutAllYes')"
          :busy="isSigningOut"
          @confirm="signOutEverywhere"
          @cancel="isConfirming = false"
        />
        <ProblemNote v-if="signOutProblem" :text="signOutProblem" />
      </template>
    </SettingRow>
    <p v-if="savedNote" class="m-0 pb-3 text-[13px] text-pos" role="status">{{ $t(savedNote) }}</p>
  </section>
</template>
