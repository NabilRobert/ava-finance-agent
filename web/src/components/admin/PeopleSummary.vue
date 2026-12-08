<script setup lang="ts">
// Proses Yosan's people for the window: each person's requests, entries saved, refusals
// and failures, the most active first. A person shows by name and id where they may (the
// admin, people on agreement v3), by the tag from their id otherwise. Picking one shows
// only their stories; picking them again shows everyone's.
import type { PersonCount } from '@/lib/activity'

defineProps<{ people: PersonCount[]; picked: string }>() // picked: a user id, or '' for everyone
const emit = defineEmits<{ pick: [userId: string] }>()

function idOf(row: PersonCount): string {
  return row.person?.user_id ?? row.who
}
</script>

<template>
  <section class="flex flex-col gap-2.5" data-test="people-summary">
    <h2 class="m-0 text-xl font-semibold">{{ $t('activity.people.title') }}</h2>
    <p v-if="!people.length" class="m-0 text-sm text-muted">{{ $t('activity.people.empty') }}</p>
    <ul v-else class="m-0 flex list-none flex-col overflow-hidden rounded-xs border border-line bg-card p-0">
      <li v-for="row in people" :key="row.who" class="border-t border-line first:border-t-0">
        <button
          type="button"
          class="flex w-full flex-col gap-0.5 px-3.5 py-2.5 text-left hover:bg-sunk"
          :class="picked && picked === row.person?.user_id ? 'bg-sunk' : ''"
          :disabled="!row.person"
          :aria-pressed="picked === row.person?.user_id"
          data-test="person-row"
          @click="emit('pick', picked === idOf(row) ? '' : idOf(row))"
        >
          <span class="flex flex-wrap items-baseline gap-x-1.5">
            <span class="font-semibold">{{ row.person?.display_name ?? row.who }}</span>
            <span v-if="row.person?.username" class="text-sm text-muted">@{{ row.person.username }}</span>
          </span>
          <span v-if="row.person" class="truncate font-mono text-xs text-muted">{{ row.person.user_id }}</span>
          <span class="text-sm text-muted">{{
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
