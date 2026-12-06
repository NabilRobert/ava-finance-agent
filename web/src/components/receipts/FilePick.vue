<script setup lang="ts">
// A link-looking button that opens the file picker for photos or PDFs: "Ganti" (one file),
// "Tambah lampiran" (several). It hands the chosen files up and resets, so the same file
// can be picked again.
defineProps<{ multiple?: boolean }>()
const emit = defineEmits<{ picked: [files: File[]] }>()

function pick(event: Event): void {
  const input = event.target as HTMLInputElement
  const files = [...(input.files ?? [])]
  input.value = ''
  if (files.length) emit('picked', files)
}
</script>

<template>
  <label class="cursor-pointer">
    <slot />
    <input type="file" accept="image/*,application/pdf" :multiple="multiple" class="sr-only" @change="pick" />
  </label>
</template>
