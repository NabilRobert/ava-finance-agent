<script setup lang="ts">
// "Data & privasi" (board DesktopAccount): the terms, then "Hapus dataku", which opens the
// question (DeleteMyDataDialog). While a deletion is pending, its card with the undo takes
// that place on a desktop; a phone shows it at the top of Account instead. After an undo,
// "Dibatalkan: datamu tetap ada." shows here.
import { ChevronRight, FileText, Trash2 } from 'lucide-vue-next'
import { defineAsyncComponent, ref } from 'vue'
import { useDeletion } from '@/lib/deletion'
import StatusToast from '@/components/ui/StatusToast.vue'
import DeletionPending from './DeletionPending.vue'

// Loaded when first shown (opened on demand), so the page itself loads less.
const DeleteMyDataDialog = defineAsyncComponent(() => import('./DeleteMyDataDialog.vue'))

const { deleteAfter, isJustUndone } = useDeletion()
const isAsking = ref(false)
</script>

<template>
  <section class="card flex flex-col gap-3.5 rounded-3xl p-[22px] md:p-6">
    <span class="kicker">{{ $t('account.privacy') }}</span>
    <RouterLink
      to="/terms"
      class="flex items-center gap-2.5 rounded-2xl bg-sunk px-4 py-3.5 text-[15px] font-semibold text-ink no-underline"
    >
      <FileText class="size-[18px]" aria-hidden="true" />
      <span class="flex-1">{{ $t('agreement.termsLink') }}</span>
      <ChevronRight class="size-[18px] text-muted" aria-hidden="true" />
    </RouterLink>
    <div class="my-1 h-px bg-line" />
    <DeletionPending v-if="deleteAfter" class="max-md:hidden" inset />
    <template v-else>
      <StatusToast v-if="isJustUndone" :text="$t('account.undone')" />
      <h2 class="m-0 text-[22px]">{{ $t('account.deleteTitle') }}</h2>
      <p class="m-0 text-[15px] leading-[1.55] text-muted">{{ $t('account.deleteNote') }}</p>
      <button
        type="button"
        class="flex h-11 w-fit items-center gap-2 rounded-[14px] border-[1.5px] border-neg px-[18px] text-sm font-bold text-neg"
        data-test="delete-my-data"
        @click="isAsking = true"
      >
        <Trash2 class="size-4" aria-hidden="true" />{{ $t('account.deleteButton') }}
      </button>
    </template>
    <p v-if="deleteAfter" class="m-0 text-sm text-muted md:hidden">{{ $t('account.scheduledTitle') }}</p>
    <DeleteMyDataDialog v-if="isAsking" @close="isAsking = false" />
  </section>
</template>
