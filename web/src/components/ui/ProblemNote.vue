<script setup lang="ts">
// Something Yosan couldn't do, said where it happened (boards DesktopBusinessesError, AddError):
// the text on the red tint, its alert icon swaying, rising in when it appears (motion.css:
// yb-in, yb-sway). Read out at once (role=alert).
import { CircleAlert } from 'lucide-vue-next'

defineProps<{ text: string }>()
</script>

<template>
  <p
    class="yb-in m-0 flex items-start gap-2.5 rounded-2xl bg-(--cat-red-tint) px-3.5 py-3 text-sm leading-[1.4] font-semibold text-(--cat-red-ink)"
    role="alert"
  >
    <span class="yb-sway mt-px grid shrink-0"><CircleAlert class="size-[18px]" aria-hidden="true" /></span>
    <span class="min-w-0">{{ text }}</span>
  </p>
</template>
