<script setup lang="ts">
// The people the admin approved, newest first (boards AdminPhone, DesktopAdmin, AdminSuccess):
// their tag (or the admin's own name, marked "Anda"), user id, when they joined, and the
// agreement version they accepted, in the accent colour when it isn't the newest, so it's
// clear who still owes it. Names stay with their owner, as the privacy notice says. newId:
// the person just approved, who drops in on the income tint with their name marked.
import { useI18n } from 'vue-i18n'
import { dayWithYear } from '@/lib/month'
import { handle } from '@/lib/person'
import type { Lang } from '@/lib/preferences'
import type { ApprovedPerson } from '@/lib/types'

defineProps<{ people: ApprovedPerson[]; newestVersion: number; newId?: string }>()
const { locale } = useI18n()
</script>

<template>
  <ul class="card m-0 flex list-none flex-col overflow-hidden rounded-[22px] p-0" data-test="approved-people">
    <li
      v-for="person in people"
      :key="person.user_id"
      class="flex flex-col gap-0.5 border-t border-line px-4 py-3 text-[13px] text-muted first:border-t-0 md:gap-[3px] md:px-[18px] md:py-3.5"
      :class="
        person.user_id === newId ? 'ok-drop bg-(--cat-teal-tint)/50 shadow-[inset_4px_0_0_var(--color-teal)]' : ''
      "
    >
      <span class="flex flex-wrap items-baseline gap-x-2">
        <span class="text-[15px] font-bold text-ink">
          <span v-if="person.user_id === newId" class="relative isolate"
            >{{ person.display_name ?? person.who
            }}<span
              class="ok-mark absolute -inset-x-1 top-[42%] bottom-0 -z-10 rounded-[3px] bg-(--color-mint)/85"
              aria-hidden="true"
          /></span>
          <template v-else>{{ person.display_name ?? person.who }}</template>
        </span>
        <span v-if="person.username" data-test="approved-username">{{ handle(person.username) }}</span>
        <span v-if="person.is_you" class="rounded-[10px] bg-sunk px-2 py-px text-xs font-bold">{{
          $t('admin.you')
        }}</span>
        <span class="ml-auto" :class="person.agreement_version === newestVersion ? '' : 'font-bold text-plum-ink'">
          {{
            person.agreement_version ? $t('admin.agreed', { version: person.agreement_version }) : $t('admin.notAgreed')
          }}
        </span>
      </span>
      <span class="truncate font-mono text-[11px] md:text-xs">{{ person.user_id }}</span>
      <span>
        {{ $t('admin.joined', { when: dayWithYear(person.joined_at.slice(0, 10), locale as Lang) }) }}
        <template v-if="!person.has_telegram"> · {{ $t('admin.webOnly') }}</template>
      </span>
    </li>
  </ul>
</template>
