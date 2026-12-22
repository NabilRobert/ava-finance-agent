<script setup lang="ts">
// The Assets page while it loads (board AsetLoading): the brand card breathing, then the
// lists sketched, and "Memuat…" for screen readers.
import LoadingBlock from '@/components/ui/LoadingBlock.vue'

const LIST_ROWS = 4
</script>

<template>
  <div class="flex flex-col gap-4 md:gap-6" data-test="assets-loading">
    <span class="sr-only" role="status">{{ $t('loading.page') }}</span>
    <LoadingBlock kind="card" />
    <div class="card px-[22px] py-3"><LoadingBlock kind="rows" :rows="LIST_ROWS" /></div>
  </div>
</template>
