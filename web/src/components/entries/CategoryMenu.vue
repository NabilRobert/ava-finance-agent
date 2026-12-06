<script setup lang="ts">
// The ledger's category menu: "Pindahkan ke", the categories for the entry's kind, and
// "Ingat untuk …". Picking one saves it at once and closes the menu.
import { Check, LoaderCircle } from 'lucide-vue-next'
import { categoriesFor, colorOf } from '@/lib/categories'
import { useCategoryMove } from '@/lib/categoryMove'
import type { Entry } from '@/lib/types'
import ToggleSwitch from '@/components/ToggleSwitch.vue'

const props = defineProps<{ entry: Entry; businessId: string | null }>()
const emit = defineEmits<{ changed: [entry: Entry]; close: [] }>()
const { remember, isSaving, problem, moveTo } = useCategoryMove(
  () => props.entry,
  () => props.businessId,
)

async function choose(category: string): Promise<void> {
  if (category === props.entry.category) return emit('close')
  const changed = await moveTo(category)
  if (changed) emit('changed', changed)
}
</script>

<template>
  <div class="fixed inset-0 z-20" aria-hidden="true" @click="emit('close')" />
  <div
    class="absolute top-10 -left-[11px] z-30 flex w-[280px] flex-col rounded-xs border border-line bg-card p-1.5 shadow-[0_18px_44px_rgb(6_24_32/0.2)] animate-drop"
    role="menu"
    :aria-label="$t('move.title')"
    :aria-busy="isSaving"
  >
    <span class="kicker px-2.5 pt-2 pb-1.5">{{ $t('move.title') }}</span>
    <button
      v-for="category in categoriesFor(entry.direction)"
      :key="category"
      type="button"
      role="menuitemradio"
      class="flex h-10 items-center gap-2.5 rounded-xs px-2.5 text-left text-base hover:bg-sunk disabled:opacity-60"
      :class="category === entry.category ? 'bg-sunk' : ''"
      :aria-checked="category === entry.category"
      :disabled="isSaving"
      @click="choose(category)"
    >
      <span class="size-[9px] shrink-0 rounded-xs" :style="{ background: colorOf(category) }" />
      {{ category }}
      <Check v-if="category === entry.category" class="ml-auto size-4 text-brand-ink" aria-hidden="true" />
    </button>
    <div class="mx-1 my-1.5 h-px bg-line" />
    <div class="flex min-h-11 items-center gap-2.5 px-2.5 text-[15px]">
      <span class="flex-1 leading-tight">{{
        $t('move.remember', { word: entry.transaction_name.toLowerCase() })
      }}</span>
      <LoaderCircle v-if="isSaving" class="size-4 animate-spin text-brand-ink" aria-hidden="true" />
      <ToggleSwitch v-model="remember" :label="$t('move.remember', { word: entry.transaction_name.toLowerCase() })" />
    </div>
    <p v-if="problem" class="m-0 px-2.5 pb-2 text-sm text-neg" role="alert">{{ problem }}</p>
  </div>
</template>
