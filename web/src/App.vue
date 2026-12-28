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
// A bot's /web link opened while signed in shows its code page all the same (bug 118): the
// link names whom to sign in as, and a pending sign-up stuck on Connect Telegram uses it to
// reach their main account.
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ABOUT, PAGES, landingFor, mayOpen, type Viewer } from '@/lib/pages'
import { refreshCustomCategories } from '@/lib/customCategories'
import { emailSiteKeyOf } from '@/lib/emailSignin'
import { loadMe, session } from '@/lib/session'
import { signinTokenFrom } from '@/lib/signin'
import AppShell from '@/layout/AppShell.vue'
import LinkSignIn from '@/components/signin/LinkSignIn.vue'
import SignIn from '@/components/signin/SignIn.vue'
import AgreementScreen from '@/components/agreement/AgreementScreen.vue'
import SetupScreen from '@/components/setup/SetupScreen.vue'
import UsernameScreen from '@/components/setup/UsernameScreen.vue'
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
// The username screen couldn't load or save (D144): let them in for this page load only, so
// Yosan never shuts anyone out; the next visit asks again.
const isUsernameSkipped = ref(false)
// A /web link's token opened while signed in (bug 118); null when there is none to use.
const linkToken = ref<string | null>(null)

const viewer = computed<Viewer>(() => ({
  isApproved: session.me?.status === 'approved',
  isAdmin: Boolean(session.me?.is_admin),
  hasReports: session.me?.reports === true,
  hasPlans: session.me?.plans === true,
  isFrozen: session.me?.is_frozen === true,
}))
const hasPages = computed(() => viewer.value.isApproved || viewer.value.isAdmin)
// Once we know who's visiting (or that Yosan can't be reached), /about is public for anyone
// without the pages; people with them see it inside the app. Waiting for /api/me shows the
// loading line rather than the public page, so a signed-in person doesn't see it flash.
const isPublicAbout = computed(
  () => route.name === ABOUT && (loadFailed.value || (session.me !== null && !hasPages.value)),
)

// Whether the public About's visitor is signed in; null when it isn't known, as after a failed
// /api/me, which may leave an earlier answer behind that no longer holds.
const signedInForAbout = computed(() => (loadFailed.value ? null : (session.me?.signed_in ?? null)))

async function refresh(): Promise<void> {
  try {
    await loadMe()
    loadFailed.value = false
    await takeSigninLinkIfSignedIn()
  } catch {
    loadFailed.value = true
  }
}

// A bot link opened while signed in is kept for its code page, and its token comes off the
// address bar and the history, as SignIn does when signed out (D30). Bug 118: dropping it
// left a pending sign-up no way to its main account. Signing in replaces the session.
async function takeSigninLinkIfSignedIn(): Promise<void> {
  await router.isReady()
  const token = signinTokenFrom(route.hash)
  if (!session.me?.signed_in || !token) return
  linkToken.value = token
  await router.replace({ hash: '' })
}

async function signedInByLink(): Promise<void> {
  linkToken.value = null
  await refresh()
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
// A link opened in a tab already showing Yosan changes only the address's # part.
watch(
  () => route.hash,
  (hash) => {
    if (signinTokenFrom(hash)) void takeSigninLinkIfSignedIn()
  },
)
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
  <PublicAboutPage v-else-if="isPublicAbout" :signed-in="signedInForAbout" />
  <ReportPage v-else-if="route.name === REPORT" />
  <WelcomeLayout v-else-if="loadFailed"
    ><GateNote kind="unreachable" :text="$t('common.unreachable')" can-retry @retry="refresh"
  /></WelcomeLayout>
  <WelcomeLayout v-else-if="!session.me"
    ><p class="m-0 text-lg text-muted italic" role="status">{{ $t('signin.loading') }}</p></WelcomeLayout
  >
  <LinkSignIn
    v-else-if="session.me.signed_in && linkToken"
    :key="linkToken"
    :token="linkToken"
    :bot-username="session.me.bot_username"
    is-signed-in
    :current-name="session.me.display_name ?? null"
    :current-username="session.me.username ?? null"
    @signed-in="signedInByLink"
    @leave="linkToken = null"
  />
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
  <UsernameScreen
    v-else-if="viewer.isApproved && session.me.needs_username && !session.me.delete_after && !isUsernameSkipped"
    @done="refresh"
    @unavailable="isUsernameSkipped = true"
  />
  <SetupScreen v-else-if="viewer.isApproved && session.me.needs_setup" @done="refresh" />
  <ConnectTelegram
    v-else-if="!hasPages && session.me.status === 'pending' && session.me.has_telegram === false"
    :session-key="session.me.csrf_token"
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
