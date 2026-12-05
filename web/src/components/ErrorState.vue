<script setup lang="ts">
// A page that couldn't load: what happened, that nothing is lost, and Try again.
import { CloudOff } from 'lucide-vue-next'

defineProps<{ title: string; note: string }>()
defineEmits<{ retry: [] }>()
</script>

<template>
  <section class="flex flex-col items-start gap-3 rounded-xs border border-dashed border-line p-6" role="alert">
    <CloudOff class="size-7 text-muted" aria-hidden="true" />
    <span class="text-xl font-semibold">{{ title }}</span>
    <span class="text-base text-muted">{{ note }}</span>
    <button class="btn btn-quiet" @click="$emit('retry')">{{ $t('common.retry') }}</button>
  </section>
</template>
