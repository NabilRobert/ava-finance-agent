<script setup lang="ts">
// "Nyalakan Aset?" (boards AsetOptIn, AsetOptInEn, AsetOptInJa, AsetOptInSaving,
// AsetOptInError): the assets notice (D51) in the shared notice dialog, switching assets on
// under the version shown.
import { chooseAssets, fetchNotice } from '@/lib/assets'
import NoticeOptIn from '@/components/ui/NoticeOptIn.vue'

defineEmits<{ close: []; switched: [] }>()

const switchOn = (noticeVersion: number): Promise<void> => chooseAssets(true, noticeVersion)
</script>

<template>
  <NoticeOptIn
    words="assets.optIn"
    :load="fetchNotice"
    :choose="switchOn"
    @close="$emit('close')"
    @switched="$emit('switched')"
  />
</template>
