<script setup lang="ts">
// Something that couldn't load (boards *Error): an alert card that rises in, with a red edge
// and a swaying alert icon on the red tint, what happened and that nothing is lost, and a
// breathing "Coba lagi" (motion.css: yb-in, yb-sway, yb-breathe). On a phone the button runs
// across the card; on a desktop the card is one row with the button at its end. `ghost` puts
// a greyed sketch of the page underneath, showing where it will be: the charts (Wawasan) or
// the table (Catatan).
import { CircleAlert, RotateCw } from 'lucide-vue-next'
import LoadingBlock from './LoadingBlock.vue'

const GHOST_ROWS = 4
const GHOST_NAME_WIDTHS = ['34%', '52%', '28%', '44%'] // a sketch: names of differing lengths

defineProps<{ title: string; note: string; ghost?: 'charts' | 'table' }>()
defineEmits<{ retry: [] }>()
</script>

<template>
  <div class="flex flex-col gap-[22px] md:gap-6">
    <section
      class="yb-in card flex flex-col gap-4 rounded-[20px] border-[1.5px] border-l-[6px] border-neg p-[18px] md:flex-row md:flex-wrap md:items-center md:gap-[18px] md:rounded-[22px] md:px-6 md:py-5"
      role="alert"
    >
      <div class="flex items-start gap-3.5 md:flex-[1_1_320px] md:items-center md:gap-[18px]">
        <span
          class="yb-sway grid size-11 shrink-0 place-items-center rounded-full bg-(--cat-red-tint) text-neg md:size-12"
        >
          <CircleAlert class="size-[22px]" aria-hidden="true" />
        </span>
        <span class="flex min-w-0 flex-col gap-1">
          <span class="text-[17px] font-bold md:text-[19px]">{{ title }}</span>
          <span class="text-sm leading-[1.45] text-muted md:text-[15px]">{{ note }}</span>
        </span>
      </div>
      <button type="button" class="yb-breathe btn btn-primary w-full md:w-fit md:px-6" @click="$emit('retry')">
        <RotateCw class="size-[18px]" aria-hidden="true" />{{ $t('common.retry') }}
      </button>
    </section>
    <div v-if="ghost === 'charts'" class="flex flex-col gap-6 opacity-35 grayscale" aria-hidden="true">
      <LoadingBlock kind="bars" class="[&_*]:animate-none" />
      <LoadingBlock kind="donut" class="[&_*]:animate-none" />
    </div>
    <div
      v-else-if="ghost === 'table'"
      class="overflow-hidden rounded-[20px] bg-card opacity-35 grayscale md:rounded-3xl"
      aria-hidden="true"
      data-test="ghost-table"
    >
      <div class="h-[34px] bg-sunk md:h-11" />
      <div
        v-for="row in GHOST_ROWS"
        :key="row"
        class="flex h-[52px] items-center gap-4 border-t border-line px-3.5 md:px-6"
      >
        <span class="size-8 shrink-0 rounded-full bg-sunk max-md:hidden" />
        <span class="h-2.5 w-16 rounded-[5px] bg-line" />
        <span class="flex flex-1"
          ><span class="h-2.5 rounded-[5px] bg-line" :style="{ width: GHOST_NAME_WIDTHS[row - 1] }"
        /></span>
        <span class="h-2.5 w-20 rounded-[5px] bg-line" />
      </div>
    </div>
  </div>
</template>
