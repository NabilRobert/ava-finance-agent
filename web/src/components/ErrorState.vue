<script setup lang="ts">
// Something that couldn't load (boards *Error): an alert card that rises in, with a red edge
// and a swaying alert icon on the red tint, what happened and that nothing is lost, and a
// breathing "Coba lagi" across the card (motion.css: yb-in, yb-sway, yb-breathe). With
// `ghost`, a greyed sketch of the page sits underneath, showing where it will be.
import { CircleAlert, RotateCw } from 'lucide-vue-next'
import LoadingBlock from './LoadingBlock.vue'

defineProps<{ title: string; note: string; ghost?: boolean }>()
defineEmits<{ retry: [] }>()
</script>

<template>
  <div class="flex flex-col gap-[22px]">
    <section
      class="yb-in card flex flex-col gap-4 rounded-[20px] border-[1.5px] border-l-[6px] border-neg p-[18px]"
      role="alert"
    >
      <div class="flex items-start gap-3.5">
        <span class="yb-sway grid size-11 shrink-0 place-items-center rounded-full bg-(--cat-red-tint) text-neg">
          <CircleAlert class="size-[22px]" aria-hidden="true" />
        </span>
        <span class="flex min-w-0 flex-col gap-1">
          <span class="text-[17px] font-bold">{{ title }}</span>
          <span class="text-sm leading-[1.45] text-muted">{{ note }}</span>
        </span>
      </div>
      <button type="button" class="yb-breathe btn btn-primary w-full md:w-fit md:self-end" @click="$emit('retry')">
        <RotateCw class="size-[18px]" aria-hidden="true" />{{ $t('common.retry') }}
      </button>
    </section>
    <div v-if="ghost" class="flex flex-col gap-6 opacity-35 grayscale" aria-hidden="true">
      <LoadingBlock kind="bars" class="[&_*]:animate-none" />
      <LoadingBlock kind="donut" class="[&_*]:animate-none" />
    </div>
  </div>
</template>
