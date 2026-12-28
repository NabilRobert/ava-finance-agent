<script setup lang="ts">
// The step before Terbitkan (D142): the announcement as each reader language will see it,
// where it goes (the bell for everyone who opens the web; for big and maintenance also
// Telegram now and WhatsApp with each person's next message, with Ava's counts), which text
// each language's readers get, and plainly that a sent chat message can't be taken back.
// Terbitkan sends the updated_at this preview showed, so Ava refuses it if the draft was
// edited since. Kembali leaves it a draft.
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { isToldInChats, type AnnouncementPreview, type LanguageReach } from '@/lib/announcements'
import type { Option } from '@/lib/options'
import { LANGS, LANG_NAMES, type Lang } from '@/lib/preferences'
import NoteBox from '../ui/NoteBox.vue'
import SegmentedControl from '../ui/SegmentedControl.vue'
import AnnouncementLook from './AnnouncementLook.vue'

const props = defineProps<{ preview: AnnouncementPreview; busy: boolean }>()
const emit = defineEmits<{ publish: [updatedAt: string]; back: [] }>()
const { t } = useI18n()
const readerLang = ref<Lang>('id')

// Each language in its own name, as the language switch in Account shows it.
const readerLangs = computed<Option<Lang>[]>(() => LANGS.map((value) => ({ value, label: LANG_NAMES[value] })))
const announcement = computed(() => props.preview.announcement)
const isChat = computed(() => isToldInChats(announcement.value.kind))

const whereLines = computed<string[]>(() => {
  const lines = [t('announcements.preview.whereBell')]
  if (!isChat.value) return [...lines, t('announcements.preview.bellOnly')]
  const { telegram, whatsapp } = props.preview.reach
  lines.push(t('announcements.preview.whereTelegram', { n: telegram }, telegram))
  lines.push(t('announcements.preview.whereWhatsApp', { n: whatsapp }, whatsapp))
  return lines
})

function languageLine(row: LanguageReach): string {
  const language = t(`announcements.languageNames.${row.language}`)
  const shown = t(`announcements.languageNames.${row.shown_in}`)
  return t('announcements.preview.languageRow', { n: row.people, language, shown }, row.people)
}
const languageLines = computed(() => props.preview.languages.map(languageLine))
</script>

<template>
  <section class="card flex flex-col gap-5 p-5" data-test="announcement-preview">
    <h2 class="m-0 text-xl">{{ $t('announcements.preview.heading') }}</h2>
    <SegmentedControl
      v-model="readerLang"
      class="max-w-full"
      :options="readerLangs"
      :label="$t('announcements.preview.readAs')"
      dense
    />
    <AnnouncementLook :announcement="announcement" :lang="readerLang" />
    <div class="flex flex-col gap-1.5">
      <h3 class="m-0 text-[15px] font-bold">{{ $t('announcements.preview.where') }}</h3>
      <ul class="m-0 flex list-none flex-col gap-1 p-0 text-sm" data-test="where">
        <li v-for="line in whereLines" :key="line">{{ line }}</li>
      </ul>
    </div>
    <div v-if="languageLines.length > 0" class="flex flex-col gap-1.5">
      <h3 class="m-0 text-[15px] font-bold">{{ $t('announcements.preview.languages') }}</h3>
      <ul class="m-0 flex list-none flex-col gap-1 p-0 text-sm" data-test="languages">
        <li v-for="line in languageLines" :key="line">{{ line }}</li>
      </ul>
    </div>
    <NoteBox
      v-if="isChat"
      kind="alert"
      warn
      :text="$t('announcements.preview.cantTakeBack')"
      data-test="cant-take-back"
    />
    <div class="button-row">
      <button
        type="button"
        class="btn btn-primary flex-1"
        :disabled="busy"
        :aria-busy="busy"
        data-test="publish"
        @click="emit('publish', announcement.updated_at)"
      >
        {{ $t('announcements.preview.publish') }}
      </button>
      <button type="button" class="btn btn-quiet flex-1" data-test="back" @click="emit('back')">
        {{ $t('announcements.preview.back') }}
      </button>
    </div>
  </section>
</template>
