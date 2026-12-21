<script setup lang="ts">
// A question before something can't be undone (boards DeleteEntryConfirm, DeleteReceiptConfirm):
// an inline alert box inside the drawer or viewer, with the danger action and Batal. Focus
// moves to it, so a keyboard user lands on the choice. typedWord: for the gravest ones, the
// danger action waits until that word is typed (the admin's Delete data, D91).
import { computed, onMounted, ref } from 'vue'

const props = defineProps<{
  message: string
  confirmLabel: string
  busy?: boolean
  typedWord?: string
  typedLabel?: string
}>()
defineEmits<{ confirm: []; cancel: [] }>()
const box = ref<HTMLElement | null>(null)
const typed = ref('')
const isTypedRight = computed(() => !props.typedWord || typed.value.trim() === props.typedWord)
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
    <label v-if="typedWord" class="flex flex-col gap-1 text-sm">
      {{ typedLabel }}
      <input v-model="typed" class="field font-mono" autocomplete="off" spellcheck="false" data-test="typed" />
    </label>
    <div class="flex gap-2.5">
      <button
        type="button"
        class="btn btn-sm flex-1 bg-neg font-bold text-card"
        :disabled="busy || !isTypedRight"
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
