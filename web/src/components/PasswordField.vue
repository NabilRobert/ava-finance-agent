<script setup lang="ts">
// A password box (sign-in boards: PasswordField) with an eye that shows what was typed
// (aria-pressed says which way it is). `isNew` tells password managers to offer a fresh
// password rather than fill the saved one. The page gives the hint and any refusal. Its cap is
// the server's (lib/signinSchemas.ts), so a paste is never cut shorter than the server takes.
import { Eye, EyeOff } from 'lucide-vue-next'
import { ref, useId } from 'vue'
import { MAX_PASSWORD_LENGTH } from '@/lib/signinSchemas'
import FieldProblem from './FieldProblem.vue'

const password = defineModel<string>({ required: true })
defineProps<{ label: string; isNew?: boolean; hint?: string; error?: string; disabled?: boolean }>()
const id = useId()
const isShown = ref(false)
</script>

<template>
  <div class="flex flex-col gap-1.5">
    <label :for="id" class="text-[15px] font-bold">{{ label }}</label>
    <div class="relative">
      <input
        :id="id"
        v-model="password"
        :type="isShown ? 'text' : 'password'"
        :autocomplete="isNew ? 'new-password' : 'current-password'"
        :maxlength="MAX_PASSWORD_LENGTH"
        :disabled="disabled"
        :aria-invalid="error ? true : undefined"
        :aria-describedby="error ? `${id}-problem` : hint ? `${id}-hint` : undefined"
        class="field h-[52px] w-full bg-page pr-12 focus:border-2 focus:border-brand disabled:opacity-60"
        :class="{ 'border-2 border-neg': error }"
      />
      <button
        type="button"
        class="absolute inset-y-0 right-1 grid w-11 place-items-center text-muted"
        :aria-label="$t('email.password.show')"
        :aria-pressed="isShown"
        :disabled="disabled"
        @click="isShown = !isShown"
      >
        <EyeOff v-if="isShown" class="size-5" aria-hidden="true" />
        <Eye v-else class="size-5" aria-hidden="true" />
      </button>
    </div>
    <FieldProblem v-if="error" :id="`${id}-problem`" :text="error" />
    <span v-else-if="hint" :id="`${id}-hint`" class="text-[13px] leading-[1.45] text-muted">{{ hint }}</span>
  </div>
</template>
