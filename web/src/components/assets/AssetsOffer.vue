<script setup lang="ts">
// The offer to switch assets on (board MoreAsetOff): on the brand card, what Assets is and
// that it stays off until switched on, and a gold "Baca & nyalakan" that opens the notice.
// More shows it while assets are off, and so does the Assets page's own address.
import { Gem, Power } from 'lucide-vue-next'

const emit = defineEmits<{ read: [] }>()
</script>

<template>
  <section class="flex flex-col gap-2.5 rounded-3xl bg-pattern-brand p-[18px] text-on-brand" data-test="assets-offer">
    <div class="flex items-center gap-3">
      <span class="grid size-11 shrink-0 place-items-center rounded-full bg-gold text-on-gold">
        <Gem class="size-[22px]" aria-hidden="true" />
      </span>
      <span class="flex flex-col">
        <span class="kicker text-on-brand-muted!">{{ $t('assets.offer.kicker') }}</span>
        <span class="font-display text-[22px]">{{ $t('nav.assets') }}</span>
      </span>
    </div>
    <span class="text-[14.5px] leading-[1.45]">{{ $t('assets.offer.note') }}</span>
    <button
      type="button"
      class="btn btn-sm w-fit bg-gold px-4 text-[15px] font-bold text-on-gold"
      data-test="read-notice"
      @click="emit('read')"
    >
      <Power class="size-[18px]" aria-hidden="true" />{{ $t('assets.offer.button') }}
    </button>
  </section>
</template>
