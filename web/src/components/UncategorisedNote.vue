<script setup lang="ts">
// "5 entries have no category · Look": a nudge to sort them, linking to Entries. Home
// shows it on a business's view, Wawasan for everyone; nothing shows when every entry has one.
import SectionHead from './SectionHead.vue'

defineProps<{ count: number }>()
</script>

<template>
  <section v-if="count" class="flex flex-col gap-2" data-test="uncategorised">
    <SectionHead :title="$t('home.business.check')" />
    <RouterLink
      to="/entries"
      class="flex items-center justify-between border-b border-line py-2.5 text-ink no-underline"
    >
      {{ $t('home.business.uncategorised', { n: count }) }}
      <span class="text-[15px] text-plum-ink">{{ $t('home.business.look') }}</span>
    </RouterLink>
  </section>
</template>
