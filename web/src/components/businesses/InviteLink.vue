<script setup lang="ts">
// An owner's invite link, under their business (boards Businesses, DesktopBusinesses,
// BusinessesSuccess): on the sunk colour, how long it lasts, the link and Salin, which turns
// the income colour and pops its check once copied ("Tersalin"). Making a link is a request,
// so it waits for the owner to ask for one. Links last 7 days (INVITE_DAYS).
import { Check, Copy, LoaderCircle } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError, postJson } from '@/lib/api'
import { shortDate } from '@/lib/month'

const INVITE_DAYS = 7 // src/ava/people/businesses.py: INVITE_LIFETIME
const DAY_MS = 86_400_000

const props = defineProps<{ businessId: string }>()
const emit = defineEmits<{ problem: [message: string] }>()
const { t, locale } = useI18n()
const link = ref('')
const isMaking = ref(false)
const isCopied = ref(false)
const field = ref<HTMLInputElement | null>(null)
const fieldId = computed(() => `invite-${props.businessId}`)
const validUntil = computed(() =>
  shortDate(new Date(Date.now() + INVITE_DAYS * DAY_MS).toISOString().slice(0, 10), locale.value),
)

// A business made after plans started can't invite yet (D131); anything else is the network.
function inviteProblem(error: unknown): string {
  const isOff = error instanceof ApiError && error.reason === 'invites_off'
  return t(isOff ? 'businesses.invitesOff' : 'common.unreachable')
}

async function makeLink(): Promise<void> {
  isMaking.value = true
  try {
    link.value = (await postJson<{ link: string }>(`/api/businesses/${props.businessId}/invites`)).link
  } catch (error) {
    emit('problem', inviteProblem(error))
  } finally {
    isMaking.value = false
  }
}

// A browser may refuse the clipboard (no permission, page not focused): the link is then
// selected in its field, so it can be copied by hand.
async function copy(): Promise<void> {
  try {
    await navigator.clipboard.writeText(link.value)
    isCopied.value = true
  } catch {
    field.value?.select()
  }
}
</script>

<template>
  <div class="flex flex-col gap-2 rounded-2xl bg-sunk p-3 md:gap-2.5 md:rounded-[18px] md:p-4">
    <label :for="fieldId" class="text-[13px] text-muted md:text-sm md:font-semibold"
      ><span class="md:hidden">{{ $t('businesses.inviteShort') }}</span
      ><span class="max-md:hidden">{{ $t('businesses.inviteUntil', { date: validUntil }) }}</span></label
    >
    <div v-if="link" class="flex gap-2 md:gap-2.5">
      <input
        :id="fieldId"
        ref="field"
        class="field h-[42px] min-w-0 flex-1 text-sm md:h-[46px] md:text-[15px]"
        :value="link"
        readonly
        data-test="invite-link"
      />
      <button
        class="btn btn-sm btn-primary min-w-[104px] shadow-[0_3px_0_var(--color-ledge-brand)] md:h-12 md:rounded-2xl md:text-[15px]"
        :class="isCopied ? 'bg-(--cat-teal-ink)! text-card!' : ''"
        data-test="invite-copy"
        @click="copy"
      >
        <span v-if="isCopied" class="ok-pop inline-grid"><Check class="size-4" aria-hidden="true" /></span>
        <Copy v-else class="size-4" aria-hidden="true" />
        <span :role="isCopied ? 'status' : undefined">{{
          isCopied ? $t('businesses.copied') : $t('businesses.copy')
        }}</span>
      </button>
    </div>
    <button
      v-else
      :id="fieldId"
      class="btn btn-sm btn-quiet w-fit"
      :disabled="isMaking"
      :aria-busy="isMaking"
      data-test="invite-make"
      @click="makeLink"
    >
      <LoaderCircle v-if="isMaking" class="size-4 animate-spin" aria-hidden="true" />
      {{ isMaking ? $t('loading.inviting') : $t('businesses.makeLink') }}
    </button>
    <span class="text-sm leading-[1.45] text-muted max-md:hidden">{{ $t('businesses.inviteNote') }}</span>
  </div>
</template>
