<script setup lang="ts">
// A QR code of any text, for a phone to scan from a computer's screen (first used for the
// wa.me link that connects WhatsApp, W3). Drawn as SVG by the `qrcode` library and shown
// through an <img>, so nothing is put into the page as HTML. The library loads only when a
// code is first drawn, so pages that never show one don't download it. The code stays black
// on white whatever the theme: scanners need the contrast.
import { ref, watch } from 'vue'

const props = defineProps<{
  text: string
  label: string // what the picture is, for screen readers
}>()

const QUIET_ZONE_MODULES = 1 // the white border scanners need, in code squares; 1 keeps it small

const source = ref('')

watch(
  () => props.text,
  async (text) => {
    const { default: QRCode } = await import('qrcode')
    const svg = await QRCode.toString(text, { type: 'svg', margin: QUIET_ZONE_MODULES })
    source.value = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
  },
  { immediate: true },
)
</script>

<template>
  <img v-if="source" :src="source" :alt="label" class="size-36 rounded-lg bg-white p-1" data-test="qr-code" />
</template>
