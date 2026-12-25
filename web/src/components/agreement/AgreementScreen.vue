<script setup lang="ts">
// The agreement before Yosan's pages (D35; board Agreement): six short parts on a card,
// with the full text a tap away, then "Saya setuju" and "Tidak setuju". The parts are
// written for one version; another version shows only the full text. A newcomer's acceptance registers them; until then nothing is kept.
// Declining as a newcomer signs out, so the cookie, all there was, goes too; someone
// already in Ava keeps their data and can read the text again or delete it.
// The text's box takes what height the screen has left and scrolls inside, so the two
// buttons stay in view without a page scroll (WelcomeLayout). On a phone its size is
// contained, so the card's minimum counts the box at its 120px floor, not the whole text:
// when even the floor has no room, the page scrolls rather than the buttons spilling.
import { Check } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/lib/api'
import { acceptAgreement, useAgreement } from '@/lib/agreement'
import { signOut } from '@/lib/session'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import DeleteMyData from '@/components/account/DeleteMyData.vue'
import GateNote from '@/components/signin/GateNote.vue'
import WelcomeLayout from '@/components/signin/WelcomeLayout.vue'
import AgreementSummary from './AgreementSummary.vue'
import AgreementText from './AgreementText.vue'

const CHANGED = 409 // Yosan's answer when the agreement changed after it was shown
// The version agreement.summary in the message files reads: a display aid, not the agreement (D94).
const SUMMARY_VERSION = 8

const props = defineProps<{ isNewcomer: boolean }>()
const emit = defineEmits<{ done: [] }>()
const { t, te } = useI18n()
const { agreement, problem, load } = useAgreement()
const note = ref('')
// What changed, for someone already in Yosan: the note of the newest version up to this one
// that has one. A correction (D49, as v6) has none, so its predecessor's note shows.
const changeNote = computed(() => {
  if (props.isNewcomer) return ''
  for (let version = agreement.value?.version ?? 0; version > 0; version -= 1) {
    const key = `agreement.changes.v${version}`
    if (te(key)) return t(key)
  }
  return ''
})
const isAccepting = ref(false)
const isFullText = ref(false)
const hasSummary = computed(() => agreement.value?.version === SUMMARY_VERSION)
const hasDeclined = ref(false)

async function accept(): Promise<void> {
  if (!agreement.value) return
  isAccepting.value = true
  try {
    await acceptAgreement(agreement.value.version)
    emit('done')
  } catch (error) {
    if (!(error instanceof ApiError && error.status === CHANGED)) throw error
    note.value = t('agreement.changed')
    await load()
  } finally {
    isAccepting.value = false
  }
}

async function decline(): Promise<void> {
  if (props.isNewcomer) await signOut()
  hasDeclined.value = true
}

async function leave(): Promise<void> {
  await signOut()
  emit('done')
}
</script>

<template>
  <!-- Only the agreement's text box scrolls; the declined note has none, so its card must not
       shrink to the screen, or its button spills over the foot (360x640, Indonesian, 130% text). -->
  <WelcomeLayout
    hides-about-link
    :kicker="$t('agreement.kicker')"
    :head="$t('agreement.head')"
    compact
    :scrolls="!hasDeclined"
  >
    <template v-if="hasDeclined">
      <GateNote kind="declined" :text="$t(isNewcomer ? 'agreement.declinedNewcomer' : 'agreement.declinedUser')" />
      <button v-if="isNewcomer" class="btn btn-primary w-fit" @click="emit('done')">
        {{ $t('agreement.backToSignIn') }}
      </button>
      <template v-else>
        <div class="flex flex-wrap gap-2">
          <button class="btn btn-primary" @click="hasDeclined = false">{{ $t('agreement.readAgain') }}</button>
          <button class="btn btn-quiet" @click="leave">{{ $t('agreement.signOut') }}</button>
        </div>
        <DeleteMyData />
      </template>
    </template>
    <GateNote v-else-if="problem" kind="unreachable" :text="problem" />
    <p v-else-if="!agreement" class="m-0 text-lg text-muted italic" role="status">{{ $t('agreement.loading') }}</p>
    <template v-else>
      <p class="m-0 text-[15px] leading-normal">
        {{ $t(isNewcomer ? 'agreement.intro' : 'agreement.renewed') }}
      </p>
      <p v-if="changeNote" class="m-0 text-[15px] leading-normal font-semibold" data-test="agreement-change">
        {{ changeNote }}
      </p>
      <p v-if="note" class="m-0 text-[15px] text-plum-ink" role="status">{{ note }}</p>
      <article
        class="card min-h-[120px] overflow-y-auto rounded-[22px] px-[22px] py-[18px] short:py-3.5 max-md:flex-1 max-md:contain-size"
        tabindex="0"
        :aria-label="$t('agreement.head')"
        data-test="agreement-text"
      >
        <AgreementSummary v-if="hasSummary && !isFullText" />
        <AgreementText v-else :text="agreement.text" />
      </article>
      <button
        v-if="hasSummary"
        type="button"
        class="w-fit text-sm font-semibold text-plum-ink"
        :aria-expanded="isFullText"
        data-test="full-text"
        @click="isFullText = !isFullText"
      >
        {{ isFullText ? $t('agreement.readSummary') : $t('agreement.readFull') }}
      </button>
      <span class="kicker">{{ $t('agreement.version', { version: agreement.version }) }}</span>
      <!-- wraps: with a phone's larger text the two labels outgrow the card side by side -->
      <div class="flex flex-wrap gap-2.5">
        <button class="btn btn-primary flex-[1.5]" :disabled="isAccepting" data-test="accept" @click="accept">
          <BusyLabel :busy="isAccepting" :label="$t('agreement.accept')" :busy-label="$t('agreement.accepting')">
            <Check class="size-4" aria-hidden="true" />
          </BusyLabel>
        </button>
        <button class="btn btn-quiet flex-1" :disabled="isAccepting" data-test="decline" @click="decline">
          {{ $t('agreement.decline') }}
        </button>
      </div>
    </template>
  </WelcomeLayout>
</template>
