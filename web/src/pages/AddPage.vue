<script setup lang="ts">
// Adding an entry: write it the way you'd say it, or fill in the form (D20).
import { ref } from 'vue'
import { session } from '@/lib/session'
import type { SavedEntry } from '@/lib/types'
import AddEntry from '@/components/AddEntry.vue'
import BaseCard from '@/components/BaseCard.vue'

const lastSaved = ref<SavedEntry | null>(null)
</script>

<template>
  <div class="mx-auto max-w-xl space-y-4">
    <BaseCard title="What did you spend or earn?">
      <AddEntry :business-id="session.businessId" @saved="lastSaved = $event" />
    </BaseCard>
    <RouterLink v-if="lastSaved" to="/entries" class="btn btn-quiet w-full">See your entries</RouterLink>
  </div>
</template>
