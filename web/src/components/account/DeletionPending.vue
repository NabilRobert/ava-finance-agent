<script setup lang="ts">
// "Penghapusan dijadwalkan" (boards AccountDeletion, DesktopAccountDeletion): Yosan has stopped
// using the person's data and deletes it after the date; one big button undoes it. On a phone
// it is a card at the top of Account; `inset` is the desktop's version inside the privacy card.
import { useDeletion } from '@/lib/deletion'
import PendingDeletionCard from './PendingDeletionCard.vue'

defineProps<{ inset?: boolean }>()
const { deadlineText, isBusy, problem, undo } = useDeletion()
</script>

<template>
  <PendingDeletionCard
    :kicker="$t('account.privacy')"
    :title="$t('account.scheduledTitle')"
    :note="$t('account.deleting', { date: deadlineText })"
    :undo-label="$t('account.undo')"
    undo-test="undo-deletion"
    :busy="isBusy"
    :problem="problem"
    :inset="inset"
    :wide-undo="!inset"
    data-test="deletion-pending"
    @undo="undo"
  />
</template>
