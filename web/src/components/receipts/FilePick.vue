<script setup lang="ts">
// A link-looking button that opens the file picker for a photo or PDF: "Ganti", "Tambah
// lampiran". It hands the chosen file up and resets, so the same file can be picked again.
const emit = defineEmits<{ picked: [file: File] }>()

function pick(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (file) emit('picked', file)
}
</script>

<template>
  <label class="cursor-pointer">
    <slot />
    <input type="file" accept="image/*,application/pdf" class="sr-only" @change="pick" />
  </label>
</template>
