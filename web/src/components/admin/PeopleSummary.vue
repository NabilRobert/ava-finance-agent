<script setup lang="ts">
// Proses Yosan's people for the window: each person's requests, entries saved, refusals
// and failures, the most active first. Everyone shows by the tag from their id and their
// user id; only the admin also by name (the privacy notice keeps names to their owner).
// Picking anyone shows only their stories; picking them again shows everyone's. Cards two
// across on a desktop (board DesktopActivity); a phone picks people from the filter menu
// instead, so there it only says when nobody used Yosan (board ActivityEmpty).
import type { PersonCount } from '@/lib/activity'

defineProps<{ people: PersonCount[]; picked: string }>() // picked: a user id, or '' for everyone
const emit = defineEmits<{ pick: [userId: string] }>()
</script>

<template>
  <section
    class="flex flex-col gap-1 md:gap-3"
    :class="people.length ? 'max-md:hidden' : ''"
    data-test="people-summary"
  >
    <h2 class="m-0 text-xl md:text-[22px]">{{ $t('activity.people.title') }}</h2>
    <p v-if="!people.length" class="m-0 text-sm text-muted md:text-[15px]">{{ $t('activity.people.empty') }}</p>
    <ul v-else class="m-0 grid list-none grid-cols-2 gap-2.5 p-0">
      <li v-for="row in people" :key="row.who">
        <button
          type="button"
          class="flex size-full flex-col gap-0.5 rounded-[18px] border bg-card px-3.5 py-3 text-left text-[13px] text-muted"
          :class="picked === row.user_id ? 'border-brand bg-sunk' : 'border-line'"
          :aria-pressed="picked === row.user_id"
          data-test="person-row"
          @click="emit('pick', picked === row.user_id ? '' : row.user_id)"
        >
          <span
            ><span class="text-[15px] font-bold text-ink">{{ row.person?.display_name ?? row.who }}</span>
            <template v-if="row.person?.username"> @{{ row.person.username }}</template></span
          >
          <span class="truncate font-mono text-xs">{{ row.user_id }}</span>
          <span>{{
            $t('activity.people.counts', {
              requests: row.requests,
              saved: row.saved,
              refused: row.refused,
              failed: row.failed,
            })
          }}</span>
        </button>
      </li>
    </ul>
  </section>
</template>
