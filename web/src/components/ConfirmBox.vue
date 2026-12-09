<script setup lang="ts">
// A question before something can't be undone (boards DeleteEntryConfirm, DeleteReceiptConfirm):
// an inline alert box inside the drawer or viewer, with the danger action and Batal. Focus
// moves to it, so a keyboard user lands on the choice.
import { onMounted, ref } from 'vue'

defineProps<{ message: string; confirmLabel: string; busy?: boolean }>()
defineEmits<{ confirm: []; cancel: [] }>()
const box = ref<HTMLElement | null>(null)
onMounted(() => box.value?.focus())
</script>

<template>
  <div
    ref="box"
    class="flex flex-col gap-3 rounded-2xl border-[1.5px] border-neg bg-card p-4 outline-none"
    role="alertdialog"
    :aria-label="message"
    tabindex="-1"
    data-test="confirm-box"
  >
    <p class="m-0 text-[15px] font-semibold">{{ message }}</p>
    <div class="flex gap-2.5">
      <button
        type="button"
        class="btn btn-sm flex-1 bg-neg font-bold text-card"
        :disabled="busy"
        :aria-busy="busy"
        data-test="confirm"
        @click="$emit('confirm')"
      >
        {{ confirmLabel }}
      </button>
      <button type="button" class="btn btn-sm btn-quiet flex-1" @click="$emit('cancel')">
        {{ $t('common.cancel') }}
      </button>
    </div>
  </div>
</template>
