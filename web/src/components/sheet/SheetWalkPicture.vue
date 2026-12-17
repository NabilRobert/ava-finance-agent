<script setup lang="ts">
// The walkthrough's pictures (boards SheetWalk1–4): the part of Google's screen to look at,
// drawn with simple shapes in the theme's colours, the thing to tap ringed in gold. Not
// screenshots and no Google logo. Read out as one image with what it shows.
import { Link, Sheet as SheetIcon, User } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { WalkPicture } from '@/lib/sheetWalk'

const COLUMNS = ['A', 'B', 'C']
const ROWS = [1, 2, 3]
const RING = 'outline-3 outline-offset-2 outline-gold'

const props = defineProps<{ kind: WalkPicture; address: string; code: string }>()
const { t } = useI18n()
const title = computed(() => t('sheet.walk.pictures.sheetTitle'))
const label = computed(() => {
  if (props.kind === 'empty') return t('sheet.walk.pictures.empty', { title: title.value })
  if (props.kind === 'code') return t('sheet.walk.pictures.code', { code: props.code })
  return t(`sheet.walk.pictures.${props.kind}`)
})
const showsGrid = computed(() => props.kind === 'empty' || props.kind === 'code')
</script>

<template>
  <div
    role="img"
    :aria-label="label"
    class="flex flex-col gap-2.5 rounded-2xl border border-line bg-sunk p-3"
    :data-test="`walk-picture-${kind}`"
  >
    <template v-if="showsGrid">
      <div class="-mb-2.5 flex items-end gap-2.5" aria-hidden="true">
        <span class="flex gap-1 pb-2.5"><span v-for="dot in 3" :key="dot" class="size-2 rounded-full bg-line" /></span>
        <span class="flex min-w-0 items-center gap-1.5 rounded-t-[10px] bg-card px-2.5 py-1.5 text-xs font-semibold"
          ><SheetIcon class="size-3.5 shrink-0 text-pos" />{{ title }}</span
        >
      </div>
      <div
        class="grid grid-cols-[28px_1.4fr_1fr_1fr] gap-px rounded-tr-[10px] rounded-b-[10px] bg-line p-px"
        aria-hidden="true"
      >
        <span class="h-7 bg-sunk" />
        <span
          v-for="column in COLUMNS"
          :key="column"
          class="grid h-7 place-items-center bg-sunk text-xs font-bold text-muted"
          >{{ column }}</span
        >
        <template v-for="row in ROWS" :key="row">
          <span class="grid h-7 place-items-center bg-sunk text-xs font-bold text-muted">{{ row }}</span>
          <span
            v-for="column in COLUMNS"
            :key="column"
            class="grid h-7 place-items-center bg-card font-mono text-xs font-bold"
            :class="kind === 'code' && row === 1 && column === 'A' ? `relative z-1 ${RING}` : ''"
            >{{ kind === 'code' && row === 1 && column === 'A' ? code : '' }}</span
          >
        </template>
      </div>
    </template>
    <div v-else class="flex flex-col gap-3 rounded-xl bg-card p-3 shadow-(--shadow-card)" aria-hidden="true">
      <template v-if="kind === 'share'">
        <span class="text-[13px] font-bold">{{ $t('sheet.walk.pictures.shareTitle', { title }) }}</span>
        <div class="flex flex-wrap items-start gap-2.5">
          <span class="flex min-w-0 flex-[1_1_150px] rounded-lg border border-line bg-page p-1.5">
            <span
              class="flex min-w-0 items-start gap-1.5 rounded-xl bg-(--cat-blue-tint) px-2 py-1 font-mono text-xs leading-[1.35] font-semibold break-all"
              ><User class="size-3.5 shrink-0 text-brand-ink" />{{ address }}</span
            >
          </span>
          <span class="shrink-0 rounded-lg px-2 py-1.5 text-[13px] font-bold" :class="RING">{{
            $t('sheet.walk.pictures.editor')
          }}</span>
        </div>
        <span class="flex justify-end"
          ><span class="rounded-full bg-brand px-3.5 py-1.5 text-xs font-bold text-on-brand">{{
            $t('sheet.walk.pictures.send')
          }}</span></span
        >
      </template>
      <template v-else>
        <span class="h-2 w-[70%] rounded bg-line" />
        <span class="h-2 w-[45%] rounded bg-line" />
        <span class="flex items-center justify-between gap-2.5">
          <span
            class="flex items-center gap-1.5 rounded-full border border-line px-3 py-1.5 text-xs font-bold text-brand-ink"
            :class="RING"
            ><Link class="size-3.5" />{{ $t('sheet.walk.pictures.copyLink') }}</span
          >
          <span class="h-[26px] w-14 rounded-full bg-brand" />
        </span>
      </template>
    </div>
  </div>
</template>
