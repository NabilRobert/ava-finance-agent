<script setup lang="ts">
// Signing out, and deleting everything Ava keeps about the person (with 3 days to undo).
import { ref } from 'vue'
import { deleteJson, postJson } from '@/lib/api'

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
  <section class="space-y-3">
    <button class="rounded border px-4 py-2" @click="signOut">Sign out</button>
    <div class="space-x-2">
      <button class="rounded bg-red-700 px-4 py-2 text-white" @click="deleteMyData">Delete my data</button>
      <button class="rounded border px-4 py-2" @click="undo">Undo deletion</button>
    </div>
    <p v-if="note">{{ note }}</p>
  </section>
</template>
