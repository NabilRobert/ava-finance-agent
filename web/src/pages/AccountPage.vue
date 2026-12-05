<script setup lang="ts">
// Signing out, and deleting everything Ava keeps about the person (with 3 days to undo).
import { ref } from 'vue'
import { LogOut, Trash2, Undo2 } from 'lucide-vue-next'
import { deleteJson, postJson } from '@/lib/api'
import BaseCard from '@/components/BaseCard.vue'

const emit = defineEmits<{ 'signed-out': [] }>()
const note = ref('')

async function signOut(): Promise<void> {
  await postJson('/api/logout')
  emit('signed-out')
}

async function deleteMyData(): Promise<void> {
  if (!window.confirm('Delete everything Ava keeps about you? You can undo it for 3 days.')) return
  const answer = await postJson<{ delete_after: string }>('/api/deletion')
  note.value = `Ava stopped using your data. It will be deleted after ${answer.delete_after.slice(0, 10)}.`
}

async function undo(): Promise<void> {
  try {
    await deleteJson('/api/deletion')
    note.value = 'Undone: your data stays.'
  } catch {
    note.value = "There's no deletion to undo."
  }
}
</script>

<template>
  <div class="mx-auto max-w-xl space-y-4">
    <BaseCard title="Session">
      <button class="btn btn-quiet" @click="signOut"><LogOut class="size-4" /> Sign out</button>
    </BaseCard>
    <BaseCard title="Your data">
      <p class="mb-3 text-sm text-muted">
        Deleting stops Ava using your data at once. It's erased after 3 days; until then you can undo it.
      </p>
      <div class="flex flex-wrap gap-2">
        <button class="btn bg-blush text-plum" @click="deleteMyData"><Trash2 class="size-4" /> Delete my data</button>
        <button class="btn btn-quiet" @click="undo"><Undo2 class="size-4" /> Undo deletion</button>
      </div>
      <p v-if="note" class="mt-3">{{ note }}</p>
    </BaseCard>
  </div>
</template>
