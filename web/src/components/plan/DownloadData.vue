<script setup lang="ts">
// "Unduh data" beside a warning that an account will be deleted (D160): the person's whole
// export, the same file Account's row gives.
import { Download } from 'lucide-vue-next'
</script>

<template>
  <a href="/api/export" download class="btn btn-quiet no-underline" data-test="download-data">
    <Download class="size-[18px]" aria-hidden="true" />{{ $t('plan.unpaid.download') }}
  </a>
</template>
