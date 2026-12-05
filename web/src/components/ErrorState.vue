<script setup lang="ts">
// A page that couldn't load, the design's way: one row with a red edge and alert icon,
// what happened and that nothing is lost, and Try again on the right. With `ghost`, a
// greyed chart and circle sit underneath, showing where the page will be.
import { CircleAlert } from 'lucide-vue-next'
import LoadingBlock from './LoadingBlock.vue'

defineProps<{ title: string; note: string; ghost?: boolean }>()
defineEmits<{ retry: [] }>()
</script>

<template>
  <div class="flex flex-col gap-6">
    <section class="flex flex-wrap items-center gap-4 rounded-xs border border-neg bg-card px-5 py-4" role="alert">
      <CircleAlert class="size-6 shrink-0 text-neg" aria-hidden="true" />
      <span class="flex min-w-0 flex-1 flex-col gap-0.5">
        <span class="text-[19px] font-semibold">{{ title }}</span>
        <span class="text-[15px] text-muted">{{ note }}</span>
      </span>
      <button class="btn btn-primary" @click="$emit('retry')">{{ $t('common.retry') }}</button>
    </section>
    <div v-if="ghost" class="flex flex-col gap-6 opacity-35 grayscale" aria-hidden="true">
      <LoadingBlock kind="bars" class="[&_*]:animate-none" />
      <LoadingBlock kind="donut" class="[&_*]:animate-none" />
    </div>
  </div>
</template>
