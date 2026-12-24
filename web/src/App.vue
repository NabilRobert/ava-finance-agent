<script setup lang="ts">
// What a visitor sees: sign in, the agreement (D35), Connect Telegram for an email sign-up
// with no chat yet (D73), a "waiting for approval" note, the first setup once approved
// (D43), or Ava's pages; /terms shows the agreement to anyone, /report takes the code
// email's "Report it" (D97) from anyone, and /about says what Yosan is to anyone without
// the pages (the sign-in email links there).
// The admin also gets the Admin page, even while their own account waits, so they
// can approve themselves (D23). A page someone may not open sends them to their landing.
// While their deletion is pending, Yosan uses none of their data, so every page but
// Account (with the undo) and the terms sends them to Account.
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ABOUT, PAGES, landingFor, mayOpen, type Viewer } from '@/lib/pages'
import { refreshCustomCategories } from '@/lib/customCategories'
import { emailSiteKeyOf } from '@/lib/emailSignin'
import { loadMe, session } from '@/lib/session'
import { signinTokenFrom } from '@/lib/signin'
import AppShell from '@/layout/AppShell.vue'
import SignIn from '@/components/signin/SignIn.vue'
import AgreementScreen from '@/components/agreement/AgreementScreen.vue'
import SetupScreen from '@/components/setup/SetupScreen.vue'
import PublicAboutPage from '@/pages/PublicAboutPage.vue'
import ReportPage from '@/pages/ReportPage.vue'
import TermsPage from '@/pages/TermsPage.vue'
import { REPORT, TERMS } from '@/router'
import ConnectTelegram from '@/components/signin/ConnectTelegram.vue'
import GateNote from '@/components/signin/GateNote.vue'
import WelcomeLayout from '@/components/signin/WelcomeLayout.vue'

const route = useRoute()
const router = useRouter()
const loadFailed = ref(false)

const viewer = computed<Viewer>(() => ({
  isApproved: session.me?.status === 'approved',
  isAdmin: Boolean(session.me?.is_admin),
  hasReports: session.me?.reports === true,
  isFrozen: session.me?.is_frozen === true,
}))
const hasPages = computed(() => viewer.value.isApproved || viewer.value.isAdmin)
// Once we know who's visiting (or that Yosan can't be reached), /about is public for anyone
// without the pages; people with them see it inside the app. Waiting for /api/me shows the
// loading line rather than the public page, so a signed-in person doesn't see it flash.
const isPublicAbout = computed(
  () => route.name === ABOUT && (loadFailed.value || (session.me !== null && !hasPages.value)),
)

async function refresh(): Promise<void> {
  try {
    await loadMe()
    loadFailed.value = false
    await dropSigninLinkIfSignedIn()
  } catch {
    loadFailed.value = true
  }
}

// A bot link opened while already signed in isn't needed: take its token off the address
// bar and the history, as SignIn does when it uses one (D30).
async function dropSigninLinkIfSignedIn(): Promise<void> {
  await router.isReady()
  if (session.me?.signed_in && signinTokenFrom(route.hash)) await router.replace({ hash: '' })
}

// While a deletion waits, only Account (where the undo is), the agreement and /report (the code
// email's "Report it", which uses no one's data, D97) stay open; every other page goes to Account.
const PAGES_WHILE_DELETING = ['account', TERMS, REPORT]

function keepToAllowedPages(): void {
  if (!session.me?.signed_in || !hasPages.value) return
  if (session.me.delete_after && !PAGES_WHILE_DELETING.includes(String(route.name))) {
    void router.replace('/account')
    return
  }
  const page = PAGES.find((candidate) => candidate.name === route.name)
  if (page && !mayOpen(page, viewer.value)) void router.replace(landingFor(viewer.value))
}

onMounted(refresh)
watch([() => route.name, viewer, () => session.me?.delete_after], keepToAllowedPages)
// People's own categories (D60), for whoever the session shows: again on a scope switch.
watch(
  [() => viewer.value.isApproved, () => session.businessId],
  ([isApproved, businessId]) => {
    if (isApproved) void refreshCustomCategories(businessId) // the built-ins still work
  },
  { immediate: true },
)
</script>

<template>
  <TermsPage v-if="route.name === TERMS" />
  <PublicAboutPage v-else-if="isPublicAbout" :is-signed-in="session.me?.signed_in === true" />
  <ReportPage v-else-if="route.name === REPORT" />
  <WelcomeLayout v-else-if="loadFailed"
    ><GateNote kind="unreachable" :text="$t('common.unreachable')" can-retry @retry="refresh"
  /></WelcomeLayout>
  <WelcomeLayout v-else-if="!session.me"
    ><p class="m-0 text-lg text-muted italic" role="status">{{ $t('signin.loading') }}</p></WelcomeLayout
  >
  <SignIn
    v-else-if="!session.me.signed_in"
    :bot-id="session.me.bot_id"
    :bot-username="session.me.bot_username"
    :email-site-key="emailSiteKeyOf(session.me)"
    :is-sign-up-on="session.me.web_signup === true"
    @signed-in="refresh"
  />
  <AgreementScreen
    v-else-if="session.me.needs_agreement"
    :is-newcomer="session.me.status === 'unregistered'"
    @done="refresh"
  />
  <SetupScreen v-else-if="viewer.isApproved && session.me.needs_setup" @done="refresh" />
  <ConnectTelegram
    v-else-if="!hasPages && session.me.status === 'pending' && session.me.has_telegram === false"
    :is-sign-up-on="session.me.web_signup === true"
    @connected="refresh"
    @left="refresh"
  />
  <WelcomeLayout v-else-if="!hasPages && session.me.status === 'pending'" data-test="waiting">
    <GateNote kind="waiting" :title="$t('signin.thanks')" :text="$t('signin.waiting')" />
  </WelcomeLayout>
  <WelcomeLayout v-else-if="!hasPages"><GateNote kind="declined" :text="$t('signin.declined')" /></WelcomeLayout>
  <AppShell v-else :viewer="viewer" @signed-out="refresh">
    <RouterView v-slot="{ Component, route: shown }">
      <component :is="Component" :key="shown.path" @signed-out="refresh" @decided="refresh" />
    </RouterView>
  </AppShell>
</template>
