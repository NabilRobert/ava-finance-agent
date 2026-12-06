<script setup lang="ts">
// "Hapus dataku": the design's inline confirmation (no browser popup), then a scheduled
// panel with "Batalkan penghapusan" until the 3 days are up. The server doesn't yet say
// whether a deletion is pending when the page opens, so the undo link stays reachable.
import { Trash2, Undo2 } from 'lucide-vue-next'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { deleteJson, postJson } from '@/lib/api'
import { failureMessage } from '@/lib/failure'

type Step = 'idle' | 'confirming' | 'scheduled'

const { t } = useI18n()
const step = ref<Step>('idle')
const deleteAfter = ref('')
const note = ref('')

async function deleteMyData(): Promise<void> {
  try {
    const answer = await postJson<{ delete_after: string }>('/api/deletion')
    deleteAfter.value = answer.delete_after.slice(0, 10)
    step.value = 'scheduled'
    note.value = ''
  } catch (error) {
    note.value = failureMessage(error)
  }
}

async function undo(): Promise<void> {
  try {
    await deleteJson('/api/deletion')
    note.value = t('account.undone')
    step.value = 'idle'
  } catch {
    note.value = t('account.nothingToUndo')
  }
}
</script>

<template>
  <section class="flex flex-col gap-3.5 self-start rounded-xs border border-line bg-card p-[22px]">
    <span class="kicker">{{ $t('account.privacy') }}</span>
    <RouterLink to="/terms" class="w-fit text-[15px] text-plum-ink hover:underline">{{
      $t('agreement.termsLink')
    }}</RouterLink>
    <template v-if="step === 'scheduled'">
      <div class="flex flex-col gap-2.5 rounded-xs bg-sunk p-4" role="status">
        <span class="text-lg font-semibold">{{ $t('account.scheduledTitle') }}</span>
        <span class="text-[15px] leading-normal">{{ $t('account.deleting', { date: deleteAfter }) }}</span>
        <button class="btn btn-primary w-fit" @click="undo">
          <Undo2 class="size-4" aria-hidden="true" />{{ $t('account.undo') }}
        </button>
      </div>
    </template>
    <template v-else-if="step === 'confirming'">
      <span class="text-xl font-semibold">{{ $t('account.confirmTitle') }}</span>
      <span class="text-[15px] leading-normal text-muted">{{ $t('account.confirmNote') }}</span>
      <div class="flex flex-wrap gap-2">
        <button class="btn bg-neg font-semibold text-white" data-test="confirm-delete" @click="deleteMyData">
          {{ $t('account.confirmButton') }}
        </button>
        <button class="btn btn-quiet" @click="step = 'idle'">{{ $t('account.cancel') }}</button>
      </div>
    </template>
    <template v-else>
      <span class="text-xl font-semibold">{{ $t('account.deleteTitle') }}</span>
      <span class="text-[15px] leading-normal text-muted">{{ $t('account.deleteNote') }}</span>
      <button class="btn btn-danger w-fit" @click="step = 'confirming'">
        <Trash2 class="size-4" aria-hidden="true" />{{ $t('account.deleteButton') }}
      </button>
      <button class="w-fit text-sm text-muted hover:text-ink" @click="undo">{{ $t('account.undo') }}</button>
    </template>
    <p v-if="note" class="m-0 text-[15px]" role="status">{{ note }}</p>
  </section>
</template>
