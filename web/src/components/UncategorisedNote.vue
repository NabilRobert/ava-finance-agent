<script setup lang="ts">
// "Perlu dicek · 2 catatan tanpa kategori · Lihat": a link to Entries to sort them; nothing
// shows when every entry has a category. The card (component sheet: UncategorisedNote) is a
// dashed card, on Wawasan and Home's desktop; band is the slim gold row under its own heading
// on a business's phone Home (board BusinessHome).
import { Tag } from 'lucide-vue-next'

defineProps<{ count: number; band?: boolean }>()
</script>

<template>
  <section v-if="count && band" class="flex flex-col gap-[5px]">
    <h2 class="kicker m-0 text-muted">{{ $t('home.business.check') }}</h2>
    <RouterLink
      to="/entries"
      class="flex h-10 items-center gap-2.5 rounded-[14px] bg-(--cat-gold-tint) pr-1.5 pl-3.5 text-ink no-underline"
      data-test="uncategorised"
    >
      <Tag class="size-[18px] shrink-0 text-(--cat-gold-ink)" aria-hidden="true" />
      <span class="flex-1 text-sm font-semibold">{{ $t('home.business.uncategorised', { n: count }) }}</span>
      <span class="rounded-[11px] bg-card px-3 py-[5px] text-[13px] font-bold text-plum-ink">{{
        $t('home.business.look')
      }}</span>
    </RouterLink>
  </section>
  <RouterLink
    v-else-if="count"
    to="/entries"
    class="flex items-center gap-3 rounded-[18px] border border-dashed border-plum-ink bg-card px-4 py-3.5 text-ink no-underline"
    data-test="uncategorised"
  >
    <span class="grid size-9 shrink-0 place-items-center rounded-full bg-(--cat-red-tint) text-neg">
      <Tag class="size-[18px]" aria-hidden="true" />
    </span>
    <span class="flex min-w-0 flex-1 flex-col">
      <span class="kicker">{{ $t('home.business.check') }}</span>
      <span class="text-[15px] font-semibold">{{ $t('home.business.uncategorised', { n: count }) }}</span>
    </span>
    <span class="text-sm font-bold text-plum-ink">{{ $t('home.business.look') }}</span>
  </RouterLink>
</template>
