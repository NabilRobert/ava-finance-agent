<script setup lang="ts">
// The box for a payer's number (D153), in ContactNumberCard: why it is asked, the box, and
// Ava's word on what is wrong with it. The number WhatsApp gave Yosan is offered as a button
// that only fills the box in, so nothing is kept until they save it. No code is sent to check
// the number, so the hint asks them to look again.
import { computed, onMounted, ref, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import { useBusyAction } from '@/lib/busyAction'
import { NUMBER_MAX_TYPED, saveContactNumber, type NumberProblem } from '@/lib/contactNumber'
import BusyLabel from '../ui/BusyLabel.vue'
import FieldProblem from '../ui/FieldProblem.vue'
import ProblemNote from '../ui/ProblemNote.vue'

const props = defineProps<{
  current: string | null // the number they are changing; null: none yet
  suggestion: string | null // WhatsApp's; null: it gave none, or they have a number
  saveLabel: string
  backLabel: string | null // the way out without saving; null: the box is all there is
  isFocused: boolean // it took the place of what they pressed, so typing can start
}>()
const emit = defineEmits<{ saved: []; cancel: [] }>()
const { t } = useI18n()
const id = useId()
const box = ref<HTMLInputElement | null>(null)
const typed = ref(props.current ?? '')
const refusal = ref<NumberProblem | null>(null)
const { isBusy, problem, run } = useBusyAction()
const refusalText = computed(() => (refusal.value ? t(`plan.contactNumber.problems.${refusal.value}`) : ''))

// Focus alone may leave the field behind a phone's bottom bar, so it is brought to the middle.
onMounted(() => {
  if (!props.isFocused) return
  box.value?.focus()
  box.value?.scrollIntoView?.({ block: 'center' }) // ?. : jsdom has no scrollIntoView
})

async function save(): Promise<void> {
  refusal.value = null
  const isAnswered = await run(async () => {
    refusal.value = (await saveContactNumber(typed.value)).problem
  })
  if (isAnswered && refusal.value === null) emit('saved')
}

function useSuggestion(): void {
  typed.value = props.suggestion ?? ''
  refusal.value = null
}
</script>

<template>
  <form class="flex flex-col gap-3.5" data-test="contact-number-form" @submit.prevent="save">
    <div class="flex flex-col gap-1.5">
      <label :for="id" class="text-[15px] font-bold">{{ $t('plan.contactNumber.label') }}</label>
      <input
        :id="id"
        ref="box"
        v-model.trim="typed"
        type="tel"
        inputmode="tel"
        autocomplete="tel"
        :maxlength="NUMBER_MAX_TYPED"
        :disabled="isBusy"
        :aria-invalid="refusalText ? true : undefined"
        :aria-describedby="`${id}-problem ${id}-hint`"
        class="field h-[52px] w-full bg-page focus:border-2 focus:border-brand disabled:opacity-60"
        :class="{ 'border-2 border-neg': refusalText }"
        data-test="contact-number-input"
      />
      <FieldProblem v-if="refusalText" :id="`${id}-problem`" :text="refusalText" data-test="contact-number-problem" />
      <button
        v-if="suggestion && typed !== suggestion"
        type="button"
        class="min-h-11 w-fit text-left text-sm font-bold break-words text-brand-ink underline underline-offset-2"
        data-test="contact-number-suggestion"
        @click="useSuggestion"
      >
        {{ $t('plan.contactNumber.useSuggestion', { number: suggestion }) }}
      </button>
      <span :id="`${id}-hint`" class="text-[12.5px] leading-[1.45] text-muted">{{
        $t('plan.contactNumber.hint')
      }}</span>
    </div>
    <ProblemNote v-if="problem" :text="problem" />
    <div class="flex flex-wrap gap-2.5">
      <button
        type="submit"
        class="btn btn-primary w-full md:w-fit"
        :disabled="isBusy || typed === ''"
        data-test="contact-number-save"
      >
        <BusyLabel :busy="isBusy" :label="saveLabel" :busy-label="$t('plan.contactNumber.saving')" />
      </button>
      <button
        v-if="backLabel"
        type="button"
        class="btn btn-quiet w-full md:w-fit"
        :disabled="isBusy"
        data-test="contact-number-keep"
        @click="$emit('cancel')"
      >
        {{ backLabel }}
      </button>
    </div>
  </form>
</template>
