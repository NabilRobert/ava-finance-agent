<script setup lang="ts">
// Fixing a saved entry from a story, on Proses Yosan or its Logs page: the entry form with the
// fix's words, saved through PATCH /api/admin/entries/{id} (lib/activity.ts: fixEntry). The
// page reloads its list once it's saved.
import { fixEntry, type FixTarget } from '@/lib/activity'
import type { EntryChanges } from '@/lib/types'
import EntryFormPanel from '@/components/entries/EntryFormPanel.vue'

const props = defineProps<{ target: FixTarget }>()
const emit = defineEmits<{ close: []; saved: [] }>()

async function save(changes: EntryChanges): Promise<void> {
  await fixEntry(props.target, changes)
  emit('saved')
}
</script>

<template>
  <EntryFormPanel
    :entry="target.entry"
    :kicker="$t('activity.fix.kicker')"
    :title="$t('activity.fix.title', { name: target.entry.transaction_name })"
    :note="$t('activity.fix.note', { owner: target.owner })"
    :save-label="$t('activity.fix.save')"
    :can-change-kind="false"
    :save="save"
    @close="emit('close')"
  />
</template>
