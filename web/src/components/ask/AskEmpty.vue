<script setup lang="ts">
// Ask before the first message: Ava's mark, what it can do, and four examples to start
// from, two questions and two entries. On a phone the mark sits above, one column.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AvaMark from './AvaMark.vue'

defineEmits<{ pick: [text: string] }>()
const { t } = useI18n()
const examples = computed(() => [
  { kind: t('ask.kindAsk'), text: t('ask.examples.coffee'), isEntry: false },
  { kind: t('ask.kindAsk'), text: t('ask.examples.bills'), isEntry: false },
  { kind: t('ask.kindNote'), text: t('ask.examples.lunch'), isEntry: true },
  { kind: t('ask.kindNoteReceipt'), text: t('ask.examples.groceries'), isEntry: true },
])
</script>

<template>
  <div class="flex flex-1 flex-col justify-center gap-[22px] py-4">
    <div class="flex items-center gap-[18px] max-md:flex-col max-md:items-start max-md:gap-3.5">
      <AvaMark size="large" />
      <div class="flex flex-col gap-1">
        <span class="text-[26px] leading-tight font-semibold md:text-[30px]">{{ $t('ask.emptyTitle') }}</span>
        <span class="text-base leading-normal text-muted"
          ><span class="md:hidden">{{ $t('ask.emptyNoteShort') }}</span
          ><span class="max-md:hidden">{{ $t('ask.emptyNote') }}</span></span
        >
      </div>
    </div>
    <div class="grid grid-cols-1 gap-2.5 md:grid-cols-2">
      <button
        v-for="example in examples"
        :key="example.text"
        class="flex flex-col gap-1 rounded-xl border border-line bg-card px-4 py-3.5 text-left transition duration-(--dur-ui) hover:-translate-y-px hover:border-plum"
        @click="$emit('pick', example.text)"
      >
        <span
          class="text-xs tracking-[0.07em] uppercase"
          :class="example.isEntry ? 'text-plum-ink' : 'text-brand-ink'"
          >{{ example.kind }}</span
        >
        <span class="text-[17px] italic">“{{ example.text }}”</span>
      </button>
    </div>
  </div>
</template>
