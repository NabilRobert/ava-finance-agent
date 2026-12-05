<script setup lang="ts">
// What a visitor sees: sign in, a "waiting for approval" note, or Ava's pages.
// The admin also gets the Admin page, even while their own account waits, so they
// can approve themselves (D23). A page someone may not open sends them to their landing.
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { PAGES, landingFor, mayOpen, type Viewer } from '@/lib/pages'
import { loadMe, session } from '@/lib/session'
import AppShell from '@/layout/AppShell.vue'
import SignIn from '@/components/SignIn.vue'
import WelcomeLayout from '@/components/signin/WelcomeLayout.vue'

const route = useRoute()
const router = useRouter()
const loadFailed = ref(false)

const viewer = computed<Viewer>(() => ({
  isApproved: session.me?.status === 'approved',
  isAdmin: Boolean(session.me?.is_admin),
}))
const hasPages = computed(() => viewer.value.isApproved || viewer.value.isAdmin)

async function refresh(): Promise<void> {
  try {
    await loadMe()
    loadFailed.value = false
  } catch {
    loadFailed.value = true
  }
}

function keepToAllowedPages(): void {
  if (!session.me?.signed_in || !hasPages.value) return
  const page = PAGES.find((candidate) => candidate.name === route.name)
  if (page && !mayOpen(page, viewer.value)) void router.replace(landingFor(viewer.value))
}

onMounted(refresh)
watch([() => route.name, viewer], keepToAllowedPages)
</script>

<template>
  <WelcomeLayout v-if="loadFailed"
    ><p class="m-0 text-lg" role="alert">{{ $t('common.unreachable') }}</p></WelcomeLayout
  >
  <WelcomeLayout v-else-if="!session.me"
    ><p class="m-0 text-lg text-muted italic">{{ $t('signin.loading') }}</p></WelcomeLayout
  >
  <SignIn
    v-else-if="!session.me.signed_in"
    :bot-id="session.me.bot_id"
    :bot-username="session.me.bot_username"
    @signed-in="refresh"
  />
  <WelcomeLayout v-else-if="!hasPages && session.me.status === 'pending'" data-test="waiting">
    <p class="m-0 text-lg">{{ $t('signin.waiting') }}</p>
  </WelcomeLayout>
  <WelcomeLayout v-else-if="!hasPages"
    ><p class="m-0 text-lg">{{ $t('signin.declined') }}</p></WelcomeLayout
  >
  <AppShell v-else :viewer="viewer">
    <RouterView v-slot="{ Component }">
      <component :is="Component" @signed-out="refresh" @decided="refresh" />
    </RouterView>
  </AppShell>
</template>
