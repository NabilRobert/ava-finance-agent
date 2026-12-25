<script setup lang="ts">
// How much is waiting for the admin, on the brand card (boards AdminPhone, DesktopAdmin,
// AdminSuccess, AdminLoading): the count, "MENUNGGU" and what it's made of, with the shield.
// On a phone the count sits first in gold; on a desktop it's the large figure under the
// kicker. The count rolls when it changes and a decision bursts off it (celebrateKey); while
// loading it shows as rolling zeros and the breakdown breathes.
import { ShieldCheck } from 'lucide-vue-next'
import ConfettiBurst from '@/components/brand/ConfettiBurst.vue'
import OdometerAmount from '@/components/ui/OdometerAmount.vue'

const LOADING_COUNT = '00' // the count's shape while loading

defineProps<{
  count: number | null // null while loading
  summary: string // "3 orang, 1 usaha, 1 permintaan bergabung"
  celebrateKey: number // grows with each approval, replaying the burst
}>()
</script>

<template>
  <section
    class="flex items-center gap-4 rounded-[22px] bg-pattern-brand px-[18px] py-3 text-on-brand md:gap-5 md:rounded-[28px] md:px-7 md:py-6"
    data-test="pending-hero"
  >
    <span class="relative font-display text-[40px] leading-none text-gold md:hidden">
      <OdometerAmount :text="count === null ? LOADING_COUNT : String(count)" :is-loading="count === null" />
      <ConfettiBurst v-if="celebrateKey" :key="celebrateKey" class="top-5 left-3" />
    </span>
    <span class="flex min-w-0 flex-1 flex-col gap-0.5">
      <span class="kicker text-on-brand-muted!">{{ $t('admin.pending') }}</span>
      <span class="relative font-display text-5xl leading-[1.1] max-md:hidden">
        <OdometerAmount :text="count === null ? LOADING_COUNT : String(count)" :is-loading="count === null" />
        <ConfettiBurst v-if="celebrateKey" :key="celebrateKey" class="top-6 left-4" />
      </span>
      <!-- At most 12rem, and never wider than its column, which larger text narrows on a phone. -->
      <span v-if="count === null" class="loading-bar h-3.5 w-full max-w-48 bg-on-brand/30" aria-hidden="true" />
      <span v-else class="text-sm leading-[1.35] md:text-on-brand-muted">{{ summary }}</span>
    </span>
    <ShieldCheck class="size-[34px] shrink-0 text-gold md:size-16" aria-hidden="true" />
  </section>
</template>
