<script setup lang="ts">
// One receipt, drawn out like paper from an envelope: a photo you can zoom and turn, or,
// for a PDF, a card saying it opens through Download (PDFs are never shown in the page).
import { ExternalLink, FileText, Minus, Plus, RotateCw } from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Lang } from '@/lib/preferences'
import { fileSize, isPhoto, receiptUrl } from '@/lib/receipts'
import type { Receipt } from '@/lib/types'

const ZOOM_STEP = 0.25
const MIN_ZOOM = 0.5
const MAX_ZOOM = 3
const QUARTER_TURN = 90

const props = defineProps<{ receipt: Receipt; businessId: string | null }>()
const { locale } = useI18n()
const zoom = ref(1)
const turn = ref(0)
const photo = computed(() => isPhoto(props.receipt))
const url = computed(() => receiptUrl(props.receipt, props.businessId))

watch(
  () => props.receipt.attachment_id,
  () => {
    zoom.value = 1
    turn.value = 0
  },
)

function zoomBy(step: number): void {
  zoom.value = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, zoom.value + step))
}
</script>

<template>
  <div class="flex min-h-0 flex-1 flex-col">
    <div class="grid min-h-[280px] flex-1 place-items-center overflow-auto rounded-xs bg-sunk p-4 md:min-h-0">
      <div :key="receipt.attachment_id" class="animate-pull">
        <img
          v-if="photo"
          :src="url"
          :alt="$t('receipt.label')"
          class="max-h-[60dvh] max-w-full -rotate-1 bg-[#fbfaf7] shadow-[0_10px_30px_rgb(6_24_32/0.22)] transition-transform duration-(--dur-ui)"
          :style="{ transform: `rotate(${turn - 1}deg) scale(${zoom})` }"
          data-test="receipt-photo"
        />
        <div
          v-else
          class="flex w-[250px] -rotate-1 flex-col items-center gap-3 bg-[#fbfaf7] px-4 py-8 text-center text-[#2a2a2a] shadow-[0_10px_30px_rgb(6_24_32/0.22)]"
        >
          <FileText class="size-9" aria-hidden="true" />
          <span class="text-[15px] font-semibold"
            >{{ $t('receipt.pdf') }} · {{ fileSize(receipt.size_bytes, locale as Lang) }}</span
          >
          <span class="text-sm leading-snug">{{ $t('receipt.pdfNote') }}</span>
        </div>
      </div>
    </div>
    <div v-if="photo" class="flex items-center gap-0.5 pt-2.5 max-md:hidden">
      <button
        type="button"
        class="grid size-10 place-items-center rounded-xs hover:bg-sunk"
        :title="$t('receipt.zoomOut')"
        :aria-label="$t('receipt.zoomOut')"
        @click="zoomBy(-ZOOM_STEP)"
      >
        <Minus class="size-4" aria-hidden="true" />
      </button>
      <span class="w-11 text-center text-sm text-muted">{{ Math.round(zoom * 100) }}%</span>
      <button
        type="button"
        class="grid size-10 place-items-center rounded-xs hover:bg-sunk"
        :title="$t('receipt.zoomIn')"
        :aria-label="$t('receipt.zoomIn')"
        @click="zoomBy(ZOOM_STEP)"
      >
        <Plus class="size-4" aria-hidden="true" />
      </button>
      <button
        type="button"
        class="grid size-10 place-items-center rounded-xs hover:bg-sunk"
        :title="$t('receipt.rotate')"
        :aria-label="$t('receipt.rotate')"
        @click="turn += QUARTER_TURN"
      >
        <RotateCw class="size-4" aria-hidden="true" />
      </button>
      <span class="flex-1" />
      <a
        :href="url"
        target="_blank"
        rel="noopener"
        class="grid size-10 place-items-center rounded-xs text-ink bg-none hover:bg-sunk"
        :title="$t('receipt.newTab')"
        :aria-label="$t('receipt.newTab')"
      >
        <ExternalLink class="size-4" aria-hidden="true" />
      </a>
    </div>
  </div>
</template>
