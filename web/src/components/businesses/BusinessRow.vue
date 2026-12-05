<script setup lang="ts">
// One business in "Usahamu": its name and the person's role, a status pill (Aktif, or
// waiting for the admin or the owner), Buka to switch to its view, and for an owner the
// invite link inline, with Salin to copy it. Links last 7 days (INVITE_LIFETIME).
import { Copy, LoaderCircle } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { postJson } from '@/lib/api'
import { shortDate } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import { session } from '@/lib/session'
import type { Business } from '@/lib/types'

const INVITE_DAYS = 7 // src/ava/businesses.py: INVITE_LIFETIME
const DAY_MS = 86_400_000

const props = defineProps<{ business: Business }>()
const emit = defineEmits<{ problem: [message: string] }>()
const { t, locale } = useI18n()
const router = useRouter()
const link = ref('')
const isMaking = ref(false)
const isCopied = ref(false)
const isActive = computed(
  () => props.business.business_status === 'approved' && props.business.membership_status === 'approved',
)
const pill = computed(() => {
  if (isActive.value)
    return { tone: 'bg-mint text-[#0d2b38]', long: t('businesses.active'), short: t('businesses.active') }
  if (props.business.business_status !== 'approved')
    return {
      tone: 'bg-blush text-[#0d2b38]',
      long: t('businesses.waitingAdmin'),
      short: t('businesses.waitingAdminShort'),
    }
  return { tone: 'bg-sunk text-muted', long: t('businesses.waitingOwner'), short: t('businesses.waitingOwnerShort') }
})
const validUntil = computed(() =>
  shortDate(new Date(Date.now() + INVITE_DAYS * DAY_MS).toISOString().slice(0, 10), locale.value as Lang),
)

async function makeLink(): Promise<void> {
  isMaking.value = true
  try {
    link.value = (await postJson<{ link: string }>(`/api/businesses/${props.business.business_id}/invites`)).link
  } catch {
    emit('problem', t('common.unreachable'))
  } finally {
    isMaking.value = false
  }
}

async function copy(): Promise<void> {
  await navigator.clipboard?.writeText(link.value)
  isCopied.value = true
}

function open(): void {
  session.businessId = props.business.business_id
  void router.push('/')
}
</script>

<template>
  <li class="flex flex-col gap-3 border-t border-line px-[18px] py-4 first:border-t-0">
    <div class="flex flex-wrap items-center gap-3">
      <span class="flex min-w-0 flex-1 flex-col">
        <span class="truncate text-[19px] font-semibold">{{ business.name }}</span>
        <span class="text-sm text-muted">{{ $t(`businesses.${business.role}`) }}</span>
      </span>
      <span class="rounded-xs px-2 py-0.5 text-[13px] whitespace-nowrap" :class="pill.tone">
        <span class="md:hidden">{{ pill.short }}</span
        ><span class="max-md:hidden">{{ pill.long }}</span>
      </span>
      <button v-if="isActive" class="btn btn-quiet h-10" @click="open">{{ $t('businesses.open') }}</button>
    </div>
    <template v-if="isActive && business.role === 'owner'">
      <div
        v-if="isMaking"
        class="flex h-11 items-center gap-2 rounded-xs bg-sunk px-3 text-sm text-muted"
        role="status"
      >
        <LoaderCircle class="size-4 animate-spin" aria-hidden="true" />{{ $t('loading.inviting') }}
      </div>
      <div v-else-if="link" class="flex flex-col gap-2 rounded-xs bg-sunk p-3.5">
        <span class="text-sm text-muted"
          ><span class="md:hidden">{{ $t('businesses.inviteShort') }}</span
          ><span class="max-md:hidden">{{ $t('businesses.inviteUntil', { date: validUntil }) }}</span></span
        >
        <div class="flex gap-2">
          <input
            class="field min-w-0 flex-1"
            :value="link"
            readonly
            data-test="invite-link"
            :aria-label="$t('businesses.invite')"
          />
          <button class="btn btn-primary" @click="copy">
            <Copy class="size-4" aria-hidden="true" />{{ isCopied ? $t('businesses.copied') : $t('businesses.copy') }}
          </button>
        </div>
        <span class="text-sm leading-snug text-muted max-md:hidden">{{ $t('businesses.inviteNote') }}</span>
      </div>
      <button v-else class="w-fit text-[15px] text-plum-ink" @click="makeLink">{{ $t('businesses.makeLink') }}</button>
    </template>
  </li>
</template>
