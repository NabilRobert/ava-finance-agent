<script setup lang="ts">
// Where a question or an entry is written, with receipts to send along: a paperclip
// opening the design's menu (a photo, the camera, a PDF), chips for the files picked,
// up to five per message, within lib/receipts.ts's limits, as Ava allows.
import { ArrowUp, Camera, FileText, Image, Paperclip, X } from 'lucide-vue-next'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { fileSize, maxBytesFor, MAX_RECEIPTS, receiptLimits } from '@/lib/receipts'
import { isPhoneScreen } from '@/lib/screen'
import ProblemNote from '@/components/ui/ProblemNote.vue'

defineProps<{ busy: boolean }>()
const emit = defineEmits<{ send: [text: string, files: File[]] }>()
const { t, locale } = useI18n()
const text = ref('')
const files = ref<File[]>([])
const note = ref('')
const isMenuOpen = ref(false)
const input = ref<HTMLInputElement | null>(null)
// The phone's narrower box takes the short placeholder.
const placeholder = isPhoneScreen() ? t('ask.placeholderShort') : t('ask.placeholder')

const menu = [
  {
    icon: Image,
    title: 'ask.attachMenu.photo',
    note: 'ask.attachMenu.photoNote',
    accept: 'image/*',
    capture: undefined,
  },
  {
    icon: Camera,
    title: 'ask.attachMenu.camera',
    note: 'ask.attachMenu.cameraNote',
    accept: 'image/*',
    capture: 'environment',
  },
  {
    icon: FileText,
    title: 'ask.attachMenu.document',
    note: 'ask.attachMenu.documentNote',
    accept: 'application/pdf',
    capture: undefined,
  },
] as const

function add(event: Event): void {
  isMenuOpen.value = false
  note.value = ''
  for (const file of (event.target as HTMLInputElement).files ?? []) {
    if (file.size > maxBytesFor(file))
      note.value = t('ask.tooBig', { name: file.name, size: fileSize(maxBytesFor(file), locale.value) })
    else if (files.value.length < MAX_RECEIPTS) files.value = [...files.value, file]
  }
}

function send(): void {
  if (!text.value.trim()) return
  emit('send', text.value.trim(), files.value)
  text.value = ''
  files.value = []
  note.value = ''
}

defineExpose({ focus: () => input.value?.focus() })
</script>

<template>
  <div class="flex flex-col gap-2">
    <form
      class="flex flex-col gap-2 rounded-xl border border-line bg-card p-[5px] shadow-[0_4px_14px_rgb(6_24_32/0.06)]"
      @submit.prevent="send"
    >
      <div v-if="files.length" class="flex flex-wrap gap-1.5 px-1 pt-1">
        <span
          v-for="file in files"
          :key="file.name"
          class="flex h-8 items-center gap-1.5 rounded-xl bg-sunk pr-1 pl-2 text-[13px]"
        >
          <FileText class="size-3.5 text-muted" aria-hidden="true" />
          <span class="max-w-36 truncate">{{ file.name }}</span>
          <button
            type="button"
            class="grid size-6 place-items-center rounded-xl hover:bg-line"
            :aria-label="$t('ask.removeFile', { name: file.name })"
            @click="files = files.filter((f) => f !== file)"
          >
            <X class="size-3.5" aria-hidden="true" />
          </button>
        </span>
      </div>
      <div class="relative flex items-center gap-2.5">
        <button
          type="button"
          class="grid size-11 shrink-0 place-items-center rounded-xl text-muted hover:bg-sunk"
          :aria-label="$t('ask.attach')"
          :aria-expanded="isMenuOpen"
          @click="isMenuOpen = !isMenuOpen"
        >
          <Paperclip class="size-5" aria-hidden="true" />
        </button>
        <div v-if="isMenuOpen" class="fixed inset-0 z-20" @click="isMenuOpen = false" />
        <div
          v-if="isMenuOpen"
          class="absolute bottom-14 left-0 z-30 flex w-64 flex-col rounded-xl border border-line bg-card p-1.5 shadow-[0_18px_44px_rgb(6_24_32/0.2)] animate-drop"
        >
          <label
            v-for="item in menu"
            :key="item.title"
            class="flex cursor-pointer items-center gap-3 rounded-xl px-2.5 py-2 hover:bg-sunk"
          >
            <component :is="item.icon" class="size-5 text-brand-ink" aria-hidden="true" />
            <span class="flex flex-col leading-tight"
              ><span class="text-base">{{ $t(item.title) }}</span
              ><span class="text-[13px] text-muted">{{ $t(item.note, receiptLimits(locale)) }}</span></span
            >
            <input type="file" class="sr-only" :accept="item.accept" :capture="item.capture" multiple @change="add" />
          </label>
          <span class="px-2.5 pt-1.5 pb-1 text-xs leading-snug text-muted">{{ $t('ask.attachLimit') }}</span>
        </div>
        <input
          ref="input"
          v-model="text"
          class="min-w-0 flex-1 bg-transparent text-base placeholder:text-muted focus:outline-none md:text-lg"
          :placeholder="placeholder"
          :aria-label="$t('ask.placeholder')"
        />
        <button class="btn btn-primary size-11 shrink-0 px-0" :disabled="busy" :aria-label="$t('ask.send')">
          <ArrowUp class="size-5" aria-hidden="true" />
        </button>
      </div>
    </form>
    <ProblemNote v-if="note" :text="note" />
  </div>
</template>
