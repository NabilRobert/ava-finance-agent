<script setup lang="ts">
// A short confirmation after an action (boards *Success): "Tersimpan: Kopi susu.", "Catatan
// dihapus.", "Dibatalkan: datamu tetap ada." It rises in with a check drawn (motion.css:
// ok-rise, ok-draw) on the income tint, and is read out politely (role=status). A `note`
// adds a quieter second line (board AsetAddSuccess: "10 g · dinilai Rp16.423.500").
import { Check } from 'lucide-vue-next'

defineProps<{ text: string; note?: string }>()
</script>

<template>
  <p
    class="ok-rise m-0 flex items-center gap-2.5 rounded-2xl bg-(--cat-teal-tint) px-4 py-3 text-sm font-semibold text-(--cat-teal-ink) shadow-(--shadow-card)"
    role="status"
    data-test="status-toast"
  >
    <span class="grid size-6 shrink-0 place-items-center rounded-full bg-(--cat-teal-ink) text-(--cat-teal-tint)">
      <Check class="ok-draw size-3.5" aria-hidden="true" />
    </span>
    <span v-if="note" class="flex min-w-0 flex-col">
      <span>{{ text }}</span>
      <span class="text-[13px] font-medium opacity-85">{{ note }}</span>
    </span>
    <template v-else>{{ text }}</template>
  </p>
</template>
