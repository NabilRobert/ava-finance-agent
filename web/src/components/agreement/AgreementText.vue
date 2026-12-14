<script setup lang="ts">
// The agreement's text as elements (D35): headings, paragraphs and lists, with bold spans.
// Read from Markdown by lib/agreement.ts; nothing is set as HTML. Headings carry anchors, so
// the Terms page's table of contents can link to them. `small` is the size for a sheet: the
// assets notice (board AsetOptIn), whose title the sheet already shows.
import { computed } from 'vue'
import { headingId, readAgreement, spansOf } from '@/lib/agreement'

const props = defineProps<{ text: string; small?: boolean }>()
const blocks = computed(() => readAgreement(props.text))
const HEADING_CLASS: Record<number, string> = {
  1: 'font-display text-[28px] leading-tight md:text-[34px]',
  2: 'mt-4 scroll-mt-6 font-display text-[22px] leading-tight text-brand-ink',
  3: 'mt-1 scroll-mt-6 text-base font-bold',
}
const SMALL_HEADING_CLASS: Record<number, string> = {
  1: 'font-display text-lg leading-tight',
  2: 'mt-2 font-display text-base leading-tight text-brand-ink',
  3: 'text-sm font-bold',
}
const headingClass = (level: number): string | undefined => (props.small ? SMALL_HEADING_CLASS : HEADING_CLASS)[level]
</script>

<template>
  <div class="flex flex-col gap-3 leading-[1.65]" :class="small ? 'text-sm' : 'text-[15px]'">
    <template v-for="(block, index) in blocks" :key="index">
      <component
        :is="`h${block.level + 1}`"
        v-if="block.kind === 'heading'"
        :id="block.level > 1 ? headingId(block.text) : undefined"
        :class="['m-0', headingClass(block.level)]"
      >
        {{ block.text }}
      </component>
      <p v-else-if="block.kind === 'paragraph'" class="m-0">
        <template v-for="(span, spanIndex) in spansOf(block.text)" :key="spanIndex">
          <strong v-if="span.isBold">{{ span.text }}</strong
          ><template v-else>{{ span.text }}</template>
        </template>
      </p>
      <ul v-else class="m-0 flex list-disc flex-col gap-1.5 pl-5 marker:text-muted">
        <li v-for="(item, itemIndex) in block.items" :key="itemIndex">
          <template v-for="(span, spanIndex) in spansOf(item)" :key="spanIndex">
            <strong v-if="span.isBold">{{ span.text }}</strong
            ><template v-else>{{ span.text }}</template>
          </template>
        </li>
      </ul>
    </template>
  </div>
</template>
