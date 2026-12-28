<script setup lang="ts">
// The Yosan username box (D144), for the username screen, Akun and Paket: the label, the box,
// what Ava says of the name (available, taken with a free one to use, or which rule it
// breaks) and the rule as a hint. The page passes the check's answer in and saves; a tap on
// "Use citra3" puts that name in the box. autocapitalize off, as names are lower case.
// Available is in --pos, the themes' ink for good news: the chart teal fell under 4.5:1 on
// every light theme's page (2.1 to 3.1), --pos is 4.7 or more.
import { Check } from 'lucide-vue-next'
import { computed, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import { USERNAME_MAX_LENGTH, USERNAME_MAX_TYPED, USERNAME_MIN_LENGTH, type CheckedName } from '@/lib/usernames'
import FieldProblem from './FieldProblem.vue'

const name = defineModel<string>({ required: true })
const props = defineProps<{ checked: CheckedName | null; isChecking: boolean; disabled?: boolean }>()
const { t } = useI18n()
const id = useId()
const limits = { min: USERNAME_MIN_LENGTH, max: USERNAME_MAX_LENGTH }

const isFine = computed(() => props.checked?.outcome === 'free' || props.checked?.outcome === 'own')
const problem = computed(() => {
  const checked = props.checked
  if (checked?.outcome === 'taken') return t('username.taken')
  if (checked?.outcome === 'too_many') return t('username.tooMany')
  if (checked?.outcome === 'invalid' && checked.problem) return t(`username.problems.${checked.problem}`, limits)
  return ''
})
// Offered for taken only: an invalid name's suggestion is a fresh start, not a fix of it.
const offered = computed(() => (props.checked?.outcome === 'taken' ? props.checked.suggestion : null))
</script>

<template>
  <div class="flex flex-col gap-1.5" data-test="username-field">
    <label :for="id" class="text-[15px] font-bold">{{ $t('username.label') }}</label>
    <div class="relative">
      <input
        :id="id"
        v-model.trim="name"
        type="text"
        autocomplete="username"
        autocapitalize="off"
        spellcheck="false"
        :maxlength="USERNAME_MAX_TYPED"
        :disabled="disabled"
        :aria-invalid="problem ? true : undefined"
        :aria-describedby="`${id}-state ${id}-hint`"
        class="field h-[52px] w-full bg-page pr-28 focus:border-2 focus:border-brand disabled:opacity-60"
        :class="{ 'border-2 border-neg': problem }"
        data-test="username-input"
      />
      <span
        :id="`${id}-state`"
        class="absolute top-1/2 right-3.5 flex -translate-y-1/2 items-center gap-1 text-[13px] font-semibold"
        :class="isFine ? 'text-pos' : 'text-muted'"
        role="status"
      >
        <template v-if="isChecking">{{ $t('username.checking') }}</template>
        <template v-else-if="isFine">
          <Check class="size-4" aria-hidden="true" />{{ $t(`username.${checked?.outcome}`) }}
        </template>
      </span>
    </div>
    <div v-if="problem" class="flex flex-wrap items-center gap-x-3 gap-y-1">
      <FieldProblem :text="problem" />
      <button
        v-if="offered"
        type="button"
        class="text-[13px] font-bold text-brand-ink underline underline-offset-2"
        data-test="username-use-suggestion"
        @click="name = offered"
      >
        {{ $t('username.useSuggestion', { suggestion: offered }) }}
      </button>
    </div>
    <span :id="`${id}-hint`" class="text-[12.5px] leading-[1.45] text-muted">{{ $t('username.hint', limits) }}</span>
  </div>
</template>
