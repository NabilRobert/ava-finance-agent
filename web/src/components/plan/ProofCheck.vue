<script setup lang="ts">
// The check before a proof is sent (D135): the picked photo, large enough to read the amount,
// or for a PDF its name, size and a link to open it; then "Ini bukti transfer yang benar?"
// with the amount and length it is for, and Ya, kirim, Ganti file and Batal. A photo the
// browser can't draw (some HEIC files) falls back to its name and size, never a broken picture.
// After a failed send it offers Kirim lagi instead, which doesn't ask again.
import { ExternalLink, FileText } from 'lucide-vue-next'
import { onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Lang } from '@/lib/preferences'
import { fileSize } from '@/lib/receipts'
import FilePick from '../receipts/FilePick.vue'
import BusyLabel from '../ui/BusyLabel.vue'
import ProblemNote from '../ui/ProblemNote.vue'

const props = defineProps<{
  file: File
  url: string // the file's object URL, owned by the caller
  isPdf: boolean
  forWhat: string // "For Rp120.000, 3 months.": what this proof pays for, in words
  busy: boolean
  problem: string
  hasFailed: boolean // a send of this file failed: offer Kirim lagi
}>()
defineEmits<{ yes: []; retry: []; change: [files: File[]]; cancel: [] }>()
const { locale } = useI18n()
const question = ref<HTMLElement | null>(null)
const canDraw = ref(true)

watch(
  () => props.url,
  () => (canDraw.value = true),
)
// Focus moves to the question, so a keyboard or a screen reader lands on what to answer.
onMounted(() => question.value?.focus())
</script>

<template>
  <div class="flex flex-col gap-3 rounded-[18px] bg-sunk p-3.5 md:p-4" data-test="proof-check">
    <img
      v-if="!isPdf && canDraw"
      :src="url"
      :alt="$t('plan.proof.check.photo', { name: file.name })"
      class="max-h-[60dvh] w-full rounded-xl bg-[#fbfaf7] object-contain"
      data-test="proof-check-photo"
      @error="canDraw = false"
    />
    <div v-else class="flex items-center gap-3" data-test="proof-check-file">
      <FileText class="size-8 shrink-0 text-muted" aria-hidden="true" />
      <span class="flex min-w-0 flex-col">
        <span class="font-semibold break-all">{{ file.name }}</span>
        <span class="text-sm text-muted">{{ fileSize(file.size, locale as Lang) }}</span>
        <span v-if="!isPdf" class="text-sm text-muted">{{ $t('plan.proof.check.cannotShow') }}</span>
      </span>
    </div>
    <p v-if="!isPdf && canDraw" class="m-0 text-[13px] break-all text-muted">{{ file.name }}</p>
    <a
      v-if="isPdf"
      :href="url"
      target="_blank"
      rel="noopener noreferrer"
      class="inline-flex w-fit items-center gap-1.5 text-sm font-semibold text-plum-ink"
      data-test="proof-check-open"
      ><ExternalLink class="size-4" aria-hidden="true" />{{ $t('plan.proof.check.openPdf') }}</a
    >
    <h3 ref="question" tabindex="-1" class="m-0 text-base outline-none" data-test="proof-check-question">
      {{ $t('plan.proof.check.question') }}
    </h3>
    <p class="m-0 text-sm text-muted">{{ forWhat }}</p>
    <ProblemNote v-if="problem" :text="problem" />
    <div class="flex flex-wrap gap-2.5">
      <button
        type="button"
        class="btn btn-primary"
        :disabled="busy"
        :data-test="hasFailed ? 'proof-retry' : 'proof-send'"
        @click="hasFailed ? $emit('retry') : $emit('yes')"
      >
        <BusyLabel
          :busy="busy"
          :label="$t(hasFailed ? 'plan.proof.retry' : 'plan.proof.check.yes')"
          :busy-label="$t('plan.proof.uploading')"
        />
      </button>
      <FilePick
        v-if="!busy"
        class="btn btn-quiet"
        data-test="proof-change"
        @picked="(files) => $emit('change', files)"
        >{{ $t('plan.proof.check.change') }}</FilePick
      >
      <button type="button" class="btn btn-quiet" :disabled="busy" data-test="proof-cancel" @click="$emit('cancel')">
        {{ $t('plan.proof.check.cancel') }}
      </button>
    </div>
  </div>
</template>
