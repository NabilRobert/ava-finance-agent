<script setup lang="ts">
// A list of fingerprints on the admin page: how many it holds, and a field to take someone off
// it by typing their Telegram id, phone, WhatsApp id or email. It can't show its entries, as
// they name nobody. Used for the blocked list (D91) and the free-month list (D161): what each
// one says comes as props, and the page sends the removal (lib/fingerprintList.ts).
import { ref } from 'vue'

defineProps<{
  testId: string // starts each part's data-test, as two of these share the page
  title: string
  count: string | null // the whole sentence; null until it is read
  note: string
  busy?: boolean
  result?: string // what the last removal did; empty before any
  problem?: string
}>()
const emit = defineEmits<{ remove: [identifier: string] }>()
const typed = ref('')

function remove(): void {
  if (!typed.value.trim()) return
  emit('remove', typed.value.trim())
}
</script>

<template>
  <section class="card flex flex-col gap-2.5 rounded-[22px] p-4 md:p-[18px]" :data-test="`${testId}-list`">
    <h2 class="m-0 text-[19px]">{{ title }}</h2>
    <p class="m-0 text-sm text-muted" :data-test="`${testId}-count`">{{ count ?? $t('fingerprintList.loading') }}</p>
    <form class="flex flex-wrap items-end gap-2" @submit.prevent="remove">
      <label class="flex min-w-48 flex-1 flex-col gap-1 text-sm">
        {{ $t('fingerprintList.label') }}
        <input v-model="typed" class="field" autocomplete="off" :data-test="`${testId}-typed`" />
      </label>
      <button
        type="submit"
        class="btn btn-sm btn-quiet"
        :disabled="busy || !typed.trim()"
        :data-test="`${testId}-remove`"
      >
        {{ $t('fingerprintList.remove') }}
      </button>
    </form>
    <p class="m-0 text-xs text-muted">{{ note }}</p>
    <p v-if="result" class="m-0 text-sm font-semibold" role="status">{{ result }}</p>
    <p v-if="problem" class="m-0 text-sm text-neg" role="alert">{{ problem }}</p>
  </section>
</template>
