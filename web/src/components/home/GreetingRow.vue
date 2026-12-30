<script setup lang="ts">
// The row that opens Home on a phone (boards Main, BusinessHome, StateEmpty): the person's
// avatar, a greeting over their name, and whose entries are shown. onBrand is the row inside
// the brand header; a business's name then stands as the title, in place of the person's.
// The slot ends the row (the bell).
import ScopeSwitch from '@/layout/ScopeSwitch.vue'
import PersonAvatar from '@/components/ui/PersonAvatar.vue'

defineProps<{ name: string | null; greeting: string; onBrand?: boolean; isBusiness?: boolean }>()
</script>

<template>
  <!-- With larger text the row no longer holds everything: the name keeps room for a word, and
       what ends the row wraps to the right of the next line (bug 263). -->
  <div class="flex flex-wrap items-center justify-end gap-3">
    <PersonAvatar :name="name" />
    <span class="flex min-w-14 flex-1 flex-col items-start gap-0.5">
      <span class="text-[13px]" :class="onBrand ? 'text-on-brand-muted' : 'text-muted'">{{ greeting }}</span>
      <ScopeSwitch v-if="onBrand && isBusiness" class="-ml-2.5 max-w-[calc(100%+10px)]" look="onBrandTitle" />
      <span v-else class="max-w-full truncate text-[17px] font-bold">{{ name }}</span>
    </span>
    <!-- Capped at 60% of the row, so a long business name truncates in the pill rather than
         pushing the row wider (ScopeSwitch's button must also be free to shrink to the cap). -->
    <ScopeSwitch v-if="!(onBrand && isBusiness)" :look="onBrand ? 'onBrand' : 'header'" class="max-w-[60%] shrink-0" />
    <slot />
  </div>
</template>
