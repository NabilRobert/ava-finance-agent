<script setup lang="ts">
// An email box (sign-in boards: EmailField): type=email so phones show the @ keyboard, and
// autocomplete=email so the browser offers the address it knows. The page decides what the
// address is for and why it was refused (`error`, shown under the box). Its cap is the server's
// (lib/signinSchemas.ts), longer than any real address.
import { useId } from 'vue'
import { MAX_EMAIL_TYPED } from '@/lib/signinSchemas'
import FieldProblem from './FieldProblem.vue'

const email = defineModel<string>({ required: true })
defineProps<{ label: string; error?: string; disabled?: boolean }>()
const id = useId()
</script>

<template>
  <div class="flex flex-col gap-1.5">
    <label :for="id" class="text-[15px] font-bold">{{ label }}</label>
    <input
      :id="id"
      v-model.trim="email"
      type="email"
      inputmode="email"
      autocomplete="email"
      autocapitalize="off"
      spellcheck="false"
      :maxlength="MAX_EMAIL_TYPED"
      :placeholder="$t('email.field.placeholder')"
      :disabled="disabled"
      :aria-invalid="error ? true : undefined"
      :aria-describedby="error ? `${id}-problem` : undefined"
      class="field h-[52px] bg-page focus:border-2 focus:border-brand disabled:opacity-60"
      :class="{ 'border-2 border-neg': error }"
    />
    <FieldProblem v-if="error" :id="`${id}-problem`" :text="error" />
  </div>
</template>
