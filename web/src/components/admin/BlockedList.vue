<script setup lang="ts">
// The blocked list on the admin page (D91): how many deleted blocked accounts can't sign up
// again, and a field to let one back by typing its Telegram id, phone or WhatsApp id. The
// entries are fingerprints, so they can't be listed. The page sends the removal; removed is
// how many entries the last one matched (null before any).
import { ref } from 'vue'

defineProps<{ count: number | null; busy?: boolean; removed?: number | null; problem?: string }>()
const emit = defineEmits<{ remove: [identifier: string] }>()
const typed = ref('')

function remove(): void {
  if (!typed.value.trim()) return
  emit('remove', typed.value.trim())
}
</script>

<template>
  <section class="card flex flex-col gap-2.5 rounded-[22px] p-4 md:p-[18px]" data-test="blocked-list">
    <h2 class="m-0 text-[19px]">{{ $t('blockedList.title') }}</h2>
    <p class="m-0 text-sm text-muted" data-test="blocked-count">
      {{ count === null ? $t('blockedList.loading') : $t('blockedList.count', { n: count }, count) }}
    </p>
    <form class="flex flex-wrap items-end gap-2" @submit.prevent="remove">
      <label class="flex min-w-48 flex-1 flex-col gap-1 text-sm">
        {{ $t('blockedList.label') }}
        <input v-model="typed" class="field" autocomplete="off" inputmode="tel" data-test="blocked-typed" />
      </label>
      <button type="submit" class="btn btn-sm btn-quiet" :disabled="busy || !typed.trim()" data-test="blocked-remove">
        {{ $t('blockedList.remove') }}
      </button>
    </form>
    <p class="m-0 text-xs text-muted">{{ $t('blockedList.note') }}</p>
    <p v-if="removed !== null && removed !== undefined" class="m-0 text-sm font-semibold" role="status">
      {{ removed ? $t('blockedList.removed') : $t('blockedList.noMatch') }}
    </p>
    <p v-if="problem" class="m-0 text-sm text-neg" role="alert">{{ problem }}</p>
  </section>
</template>
