<script setup lang="ts">
// Tambah and Tanya while the account is frozen for not paying (D160): why nothing can be
// recorded or asked, how it opens again, and the way to what they can still do. The banner above
// it has paying and the download. The pages stay in the menu, so the reason is where the
// person looks for it.
import type { ClosedPage } from '@/lib/pages'
import EmptyState from '../ui/EmptyState.vue'

defineProps<{ page: ClosedPage }>()
</script>

<template>
  <EmptyState :title="$t(`plan.unpaid.closed.${page}`)" data-test="unpaid-closed">
    {{ $t('plan.unpaid.closed.note') }}
    <template #action>
      <RouterLink to="/entries" class="btn btn-quiet no-underline" data-test="unpaid-entries">{{
        $t('plan.unpaid.closed.entries')
      }}</RouterLink>
    </template>
  </EmptyState>
</template>
