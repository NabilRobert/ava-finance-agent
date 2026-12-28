<script setup lang="ts">
// Writing or editing a draft announcement (D142): its kind, for maintenance the time it ends,
// then the Indonesian title and text (required) and English and Japanese (optional, each in
// its own fold, saying what a reader gets when it's left blank). Save sends nothing while a
// check fails: it shows every problem and opens the fold that has one. Batal leaves without
// saving. The page sends what Save emits.
import { computed, ref, useId, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  ANNOUNCEMENT_KINDS,
  bodyFrom,
  draftFrom,
  draftProblems,
  hasTextProblem,
  isDraftValid,
  type Announcement,
  type AnnouncementBody,
  type AnnouncementKind,
} from '@/lib/announcements'
import type { Option } from '@/lib/options'
import FieldProblem from '../ui/FieldProblem.vue'
import FoldToggle from '../ui/FoldToggle.vue'
import SegmentedControl from '../ui/SegmentedControl.vue'
import AnnouncementTextFields from './AnnouncementTextFields.vue'

// English and Japanese may be left out, so they fold; Indonesian is always open.
const OPTIONAL_LANGS = ['en', 'ja'] as const
type OptionalLang = (typeof OPTIONAL_LANGS)[number]

const props = defineProps<{ announcement: Announcement | null; busy: boolean }>() // null: a new one
const emit = defineEmits<{ save: [body: AnnouncementBody]; cancel: [] }>()
const { t } = useI18n()
const foldIds: Record<OptionalLang, string> = { en: useId(), ja: useId() }

const draft = ref(draftFrom(props.announcement))
const hasTriedSaving = ref(false)
const openFolds = ref<Record<OptionalLang, boolean>>({ en: false, ja: false })

// The form starts from the draft it edits, and starts again if the page hands it another.
function startFrom(announcement: Announcement | null): void {
  draft.value = draftFrom(announcement)
  hasTriedSaving.value = false
  openFolds.value = { en: Boolean(announcement?.texts.en), ja: Boolean(announcement?.texts.ja) }
}
watch(() => props.announcement, startFrom, { immediate: true })

const kinds = computed<Option<AnnouncementKind>[]>(() =>
  ANNOUNCEMENT_KINDS.map((value) => ({ value, label: t(`announcements.kinds.${value}`) })),
)
const problems = computed(() => draftProblems(draft.value))
const isEndsAtProblemShown = computed(() => hasTriedSaving.value && problems.value.isEndsAtMissing)

function save(): void {
  hasTriedSaving.value = true
  for (const lang of OPTIONAL_LANGS) {
    if (hasTextProblem(problems.value.texts[lang])) openFolds.value[lang] = true
  }
  if (isDraftValid(problems.value)) emit('save', bodyFrom(draft.value))
}
</script>

<template>
  <form class="card flex flex-col gap-5 p-5" data-test="announcement-form" novalidate @submit.prevent="save">
    <h2 class="m-0 text-xl">
      {{ $t(announcement ? 'announcements.form.headingEdit' : 'announcements.form.headingNew') }}
    </h2>
    <div class="flex flex-col gap-2">
      <SegmentedControl
        v-model="draft.kind"
        class="max-w-full"
        :options="kinds"
        :label="$t('announcements.form.kind')"
        scrolls-on-phone
      />
      <p class="m-0 text-sm text-muted" data-test="kind-note">{{ $t(`announcements.kindNotes.${draft.kind}`) }}</p>
    </div>
    <label v-if="draft.kind === 'maintenance'" class="flex flex-col gap-1.5 text-sm font-semibold">
      {{ $t('announcements.form.endsAt') }}
      <input
        v-model="draft.endsAt"
        type="datetime-local"
        class="field w-fit"
        :aria-invalid="isEndsAtProblemShown ? true : undefined"
        data-test="ends-at"
      />
      <span class="text-xs font-normal text-muted">{{ $t('announcements.form.endsAtNote') }}</span>
      <FieldProblem
        v-if="isEndsAtProblemShown"
        :text="$t('announcements.form.endsAtMissing')"
        data-test="ends-at-problem"
      />
    </label>
    <p class="m-0 text-sm text-muted">{{ $t('announcements.form.plainText') }}</p>
    <section class="flex flex-col gap-2">
      <h3 class="m-0 text-[15px] font-bold">{{ $t('announcements.form.sections.id') }}</h3>
      <p class="m-0 text-[13px] text-muted">{{ $t('announcements.form.fallbackNotes.id') }}</p>
      <AnnouncementTextFields
        v-model:title="draft.texts.id.title"
        v-model:body="draft.texts.id.body"
        lang="id"
        :problems="problems.texts.id"
        :shows-empty="hasTriedSaving"
      />
    </section>
    <section v-for="lang in OPTIONAL_LANGS" :key="lang" class="flex flex-col gap-2">
      <FoldToggle
        v-model="openFolds[lang]"
        :label="$t(`announcements.form.sections.${lang}`)"
        :controls="foldIds[lang]"
        :data-test="`fold-${lang}`"
      />
      <div v-show="openFolds[lang]" :id="foldIds[lang]" class="flex flex-col gap-2">
        <p class="m-0 text-[13px] text-muted">{{ $t(`announcements.form.fallbackNotes.${lang}`) }}</p>
        <AnnouncementTextFields
          v-model:title="draft.texts[lang].title"
          v-model:body="draft.texts[lang].body"
          :lang="lang"
          :problems="problems.texts[lang]"
          :shows-empty="hasTriedSaving"
        />
      </div>
    </section>
    <div class="button-row">
      <button type="submit" class="btn btn-primary flex-1" :disabled="busy" data-test="save">
        {{ $t('announcements.form.save') }}
      </button>
      <button type="button" class="btn btn-quiet flex-1" data-test="cancel" @click="emit('cancel')">
        {{ $t('common.cancel') }}
      </button>
    </div>
  </form>
</template>
