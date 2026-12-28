<script setup lang="ts">
// One business in "Usahamu" (boards Businesses, DesktopBusinesses, BusinessesSuccess): a
// round icon for the person's place in it (a shop for an owner, a briefcase for a member, a
// clock while it waits), its name, the role and a status pill (Aktif, or waiting for the
// admin or the owner), Buka to switch to its view, and an owner's invite link under it.
// On a phone the pill sits beside the role; on a desktop it sits at the end of the row.
// isNew: just made here, so it drops in on the income tint with its name marked and a burst.
import { Clock } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { businessLook } from '@/lib/businessLook'
import { session } from '@/lib/session'
import type { Business } from '@/lib/types'
import ConfettiBurst from '@/components/brand/ConfettiBurst.vue'
import InviteLink from './InviteLink.vue'

const props = defineProps<{ business: Business; isNew?: boolean }>()
const emit = defineEmits<{ problem: [message: string] }>()
const { t } = useI18n()
const router = useRouter()
const isActive = computed(
  () => props.business.business_status === 'approved' && props.business.membership_status === 'approved',
)
const isOwner = computed(() => props.business.role === 'owner')
const look = computed(() =>
  isActive.value ? businessLook(props.business.role) : { icon: Clock, swatch: 'bg-sunk text-muted' },
)
const pill = computed(() => {
  if (isActive.value) {
    const active = t('businesses.active')
    return { tone: 'bg-(--cat-teal-tint) text-(--cat-teal-ink)', long: active, short: active }
  }
  if (props.business.business_status !== 'approved')
    return {
      tone: 'bg-(--cat-red-tint) text-(--cat-red-ink)',
      long: t('businesses.waitingAdmin'),
      short: t('businesses.waitingAdminShort'),
    }
  return {
    tone: 'border border-line bg-sunk text-muted',
    long: t('businesses.waitingOwner'),
    short: t('businesses.waitingOwnerShort'),
  }
})

function open(): void {
  session.businessId = props.business.business_id
  void router.push('/')
}
</script>

<template>
  <li
    class="relative flex flex-col gap-3 border-t border-line px-4 py-3.5 first:border-t-0 md:gap-3.5 md:px-[22px] md:py-4"
    :class="isNew ? 'ok-drop bg-(--cat-teal-tint)/50 shadow-[inset_4px_0_0_var(--color-teal)]' : ''"
    :data-test="isNew ? 'business-new' : undefined"
  >
    <ConfettiBurst v-if="isNew" class="top-[30px] left-[150px]" />
    <div class="flex items-center gap-3 md:gap-3.5">
      <span
        class="grid size-11 shrink-0 place-items-center rounded-full md:size-12"
        :class="look.swatch"
        aria-hidden="true"
      >
        <component :is="look.icon" class="size-5 md:size-[22px]" />
      </span>
      <span class="flex min-w-0 flex-1 flex-col">
        <span class="truncate text-base font-bold md:text-lg" :class="isActive ? '' : 'text-muted'">
          <span v-if="isNew" class="relative isolate"
            >{{ business.name
            }}<span
              class="ok-mark absolute -inset-x-1 top-[42%] bottom-0 -z-10 rounded-[3px] bg-(--color-mint)/85"
              aria-hidden="true"
          /></span>
          <template v-else>{{ business.name }}</template>
        </span>
        <!-- With larger text a long status ("Waiting for owner") drops under the role. -->
        <span class="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-muted md:mt-0 md:text-sm">
          {{ $t(`businesses.${business.role}`) }}
          <span class="rounded-xl px-[9px] py-0.5 text-xs font-bold whitespace-nowrap md:hidden" :class="pill.tone">{{
            pill.short
          }}</span>
        </span>
      </span>
      <span
        class="rounded-xl px-3 py-[5px] text-[13px] font-bold whitespace-nowrap max-md:hidden"
        :class="pill.tone"
        data-test="business-status"
        >{{ pill.long }}</span
      >
      <button v-if="isActive" class="btn btn-sm btn-quiet h-9 px-3.5 md:h-10 md:px-[18px]" @click="open">
        {{ $t('businesses.open') }}
      </button>
    </div>
    <InviteLink
      v-if="isActive && isOwner && business.invites_open"
      :business-id="business.business_id"
      @problem="emit('problem', $event)"
    />
  </li>
</template>
