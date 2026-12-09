<script setup lang="ts">
// The notebook's cover swinging open on its spine when Ava opens (the design's "Membuka
// buku", 600ms), once per browser session. It also goes after a moment on its own, in
// case a background tab pauses the animation.
import { onMounted, ref } from 'vue'
import AvaWordmark from '@/components/AvaWordmark.vue'

const SEEN_KEY = 'ava-cover-seen'
const FALLBACK_MS = 1000

const isShown = ref(false)

function seenThisSession(): boolean {
  try {
    if (window.sessionStorage.getItem(SEEN_KEY)) return true
    window.sessionStorage.setItem(SEEN_KEY, '1')
  } catch {
    return true // no storage: skip the cover rather than show it on every page load
  }
  return false
}

onMounted(() => {
  if (seenThisSession()) return
  isShown.value = true
  setTimeout(() => (isShown.value = false), FALLBACK_MS)
})
</script>

<template>
  <div v-if="isShown" class="pointer-events-none fixed inset-0 z-50 [perspective:1800px]" aria-hidden="true">
    <div
      class="animate-cover grid size-full place-items-center bg-brand text-on-brand shadow-[inset_-16px_0_0_rgb(0_0_0/0.16)]"
      @animationend="isShown = false"
    >
      <AvaWordmark size="hero" />
    </div>
  </div>
</template>
