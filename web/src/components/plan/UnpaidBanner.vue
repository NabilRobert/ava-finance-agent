<script setup lang="ts">
// Over every page while the account is frozen for not paying (D160): since when, the day it is
// deleted, and the two ways on, paying and taking the data along. Paket says the same in its
// own first card (PlanStanding), so the shell leaves the banner out there. The freeze a person
// asked for has its own words (shell.frozen).
import { Package } from 'lucide-vue-next'
import { useI18n } from 'vue-i18n'
import { dayWithYear } from '@/lib/month'
import type { UnpaidDays } from '@/lib/ownPlan'
import type { Lang } from '@/lib/preferences'
import DownloadData from './DownloadData.vue'

defineProps<{ days: UnpaidDays }>()
const { locale } = useI18n()
const day = (iso: string): string => dayWithYear(iso, locale.value as Lang)
</script>

<template>
  <section
    class="mb-4 flex flex-col gap-3 rounded-2xl bg-(--cat-red-tint) px-4 py-3.5"
    role="status"
    data-test="unpaid-banner"
  >
    <p class="m-0 text-sm leading-[1.45] text-ink">
      {{ $t('plan.standingNote.unpaid', { frozen: day(days.frozenOn), deleted: day(days.deletedOn) }) }}
    </p>
    <div class="flex flex-wrap gap-2.5">
      <RouterLink to="/plan" class="btn btn-primary btn-sm no-underline" data-test="unpaid-pay">
        <Package class="size-4" aria-hidden="true" />{{ $t('plan.unpaid.pay') }}
      </RouterLink>
      <DownloadData class="btn-sm" />
    </div>
  </section>
</template>
