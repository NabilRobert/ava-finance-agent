<script setup lang="ts">
// One language's title and text in the announcement form (D142), each with a count against
// its limit. Over the limit says so at once; an empty required field says so only once Save
// was pressed (showsEmpty), so a fresh form isn't all red. The form owns the checks
// (lib/announcements.ts: draftProblems) and passes their result in.
import { computed, useId } from 'vue'
import { MAX_BODY_CHARS, MAX_TITLE_CHARS, lengthOf, type TextProblem, type TextProblems } from '@/lib/announcements'
import type { Lang } from '@/lib/preferences'
import FieldProblem from '../ui/FieldProblem.vue'

const props = defineProps<{ lang: Lang; problems: TextProblems; showsEmpty: boolean }>()
const title = defineModel<string>('title', { required: true })
const body = defineModel<string>('body', { required: true })
const titleHintId = useId()
const bodyHintId = useId()

const shown = (problem: TextProblem | null): TextProblem | null =>
  problem === 'empty' && !props.showsEmpty ? null : problem
const titleProblem = computed(() => shown(props.problems.title))
const bodyProblem = computed(() => shown(props.problems.body))
</script>

<template>
  <div class="flex flex-col gap-3">
    <label class="flex flex-col gap-1.5 text-sm font-semibold">
      {{ $t('announcements.form.title') }}
      <input
        v-model="title"
        class="field"
        :class="{ 'border-2 border-neg': titleProblem }"
        autocomplete="off"
        :aria-invalid="titleProblem ? true : undefined"
        :aria-describedby="titleHintId"
        :data-test="`title-${lang}`"
      />
    </label>
    <span :id="titleHintId" class="-mt-2 flex items-start gap-2 text-xs text-muted">
      <FieldProblem
        v-if="titleProblem"
        :text="$t(`announcements.form.problems.${titleProblem}`, { limit: MAX_TITLE_CHARS })"
        :data-test="`title-${lang}-problem`"
      />
      <span class="ml-auto tabular-nums" :data-test="`title-${lang}-count`">{{
        $t('announcements.form.count', { n: lengthOf(title), limit: MAX_TITLE_CHARS })
      }}</span>
    </span>
    <label class="flex flex-col gap-1.5 text-sm font-semibold">
      {{ $t('announcements.form.body') }}
      <textarea
        v-model="body"
        rows="5"
        class="field min-h-32 resize-y py-3 leading-normal font-normal"
        :class="{ 'border-2 border-neg': bodyProblem }"
        :aria-invalid="bodyProblem ? true : undefined"
        :aria-describedby="bodyHintId"
        :data-test="`body-${lang}`"
      />
    </label>
    <span :id="bodyHintId" class="-mt-2 flex items-start gap-2 text-xs text-muted">
      <FieldProblem
        v-if="bodyProblem"
        :text="$t(`announcements.form.problems.${bodyProblem}`, { limit: MAX_BODY_CHARS })"
        :data-test="`body-${lang}-problem`"
      />
      <span class="ml-auto tabular-nums" :data-test="`body-${lang}-count`">{{
        $t('announcements.form.count', { n: lengthOf(body), limit: MAX_BODY_CHARS })
      }}</span>
    </span>
  </div>
</template>
