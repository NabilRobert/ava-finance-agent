<script setup lang="ts">
// A short numeric code typed or pasted one digit per box (sign-in boards: CodeInput). Any
// code uses it: the /web link's second half today, the email codes and WhatsApp's later, so
// the length comes in as a prop. Typing moves to the next box, Backspace and the arrows
// move back, and a paste anywhere fills every box. The first box offers the phone's
// one-time-code autofill. It only edits the code: the page decides what a full code does
// (`complete`), and shows why a code was refused (`error`, with a FieldProblem under it).
// The boxes take the page colour, as the boards' text fields do, so they still show on a card.
// They may shrink below 46px on a narrow phone, where larger text widens the gaps between them.
import { computed, ref, watch } from 'vue'

const code = defineModel<string>({ required: true })
const props = defineProps<{ length: number; label: string; error?: boolean; disabled?: boolean }>()
const emit = defineEmits<{ complete: [code: string] }>()
const boxes = ref<HTMLInputElement[]>([])
const digits = computed(() => Array.from({ length: props.length }, (_unused, index) => code.value[index] ?? ''))

function digitsOnly(text: string): string {
  return text.replace(/\D/g, '')
}

// At once, not on the next tick: a fast typist's (or the phone's autofill's) next key must
// land in the next box, not in the one just filled.
function focusBox(index: number): void {
  const clamped = Math.min(Math.max(index, 0), props.length - 1)
  boxes.value[clamped]?.focus()
}

// The code with `typed` written from box `start` on (one digit typed, or a pasted run). The
// code has no gaps, so the caller starts at the first empty box at the latest.
function written(start: number, typed: string): string {
  return (code.value.slice(0, start) + typed + code.value.slice(start + typed.length)).slice(0, props.length)
}

// What was typed into box `index`: a filled box holds its old digit next to the new one,
// and only the new one counts.
function typedInto(index: number, value: string): string {
  const typed = digitsOnly(value)
  const previous = digits.value[index] ?? ''
  return previous && typed.length > 1 ? typed.replace(previous, '') : typed
}

function onInput(index: number, event: Event): void {
  const box = event.target as HTMLInputElement
  const typed = typedInto(index, box.value)
  box.value = digits.value[index] ?? '' // the box shows what the code holds, never a letter
  if (!typed) return
  const start = Math.min(index, code.value.length)
  code.value = written(start, typed)
  focusBox(start + typed.length)
}

function onPaste(event: ClipboardEvent): void {
  const pasted = digitsOnly(event.clipboardData?.getData('text') ?? '').slice(0, props.length)
  if (!pasted) return
  event.preventDefault()
  code.value = pasted
  focusBox(pasted.length)
}

function onKeydown(index: number, event: KeyboardEvent): void {
  if (event.key === 'Backspace' && !digits.value[index]) {
    event.preventDefault()
    code.value = code.value.slice(0, Math.max(index - 1, 0)) + code.value.slice(index)
    focusBox(index - 1)
  } else if (event.key === 'ArrowLeft') {
    focusBox(index - 1)
  } else if (event.key === 'ArrowRight') {
    focusBox(index + 1)
  }
}

watch(code, (value) => {
  if (value.length === props.length) emit('complete', value)
})

defineExpose({ focus: () => focusBox(code.value.length) })
</script>

<template>
  <div
    role="group"
    :aria-label="label"
    class="flex gap-2 md:gap-2.5"
    :class="{ 'ci-shake': error, 'opacity-55': disabled }"
  >
    <input
      v-for="(digit, index) in digits"
      :key="index"
      ref="boxes"
      :value="digit"
      inputmode="numeric"
      pattern="[0-9]*"
      :autocomplete="index === 0 ? 'one-time-code' : 'off'"
      :aria-label="$t('common.codeDigit', { index: index + 1, length })"
      :aria-invalid="error || undefined"
      :disabled="disabled"
      class="h-[58px] w-[46px] min-w-0 rounded-[14px] p-0 text-center text-[26px] font-bold tabular-nums transition-colors duration-(--dur-ui) outline-none focus:border-2 focus:border-brand md:h-16 md:w-14 md:text-[28px]"
      :class="[error ? 'border-2 border-neg' : 'border border-line', disabled ? 'bg-sunk' : 'bg-page']"
      @input="onInput(index, $event)"
      @paste="onPaste"
      @keydown="onKeydown(index, $event)"
    />
  </div>
</template>
