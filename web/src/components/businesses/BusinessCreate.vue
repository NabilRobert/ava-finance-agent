<script setup lang="ts">
// "Buat usaha", the admin's alone for now (D23; boards BusinessesAdmin, DesktopBusinesses,
// BusinessesSuccess, DesktopBusinessesError): on the brand card, the name and Buat in the
// accent colour. Under it, that it works at once (D105); once made, a check and "Dibuat…" in
// the income colour; if Ava refused, why (ProblemNote), with Buat breathing to try again.
import { Check } from 'lucide-vue-next'
import { ref } from 'vue'
import { postJson } from '@/lib/api'
import { failureMessage } from '@/lib/failure'
import { isPhoneScreen } from '@/lib/screen'
import ProblemNote from '@/components/ui/ProblemNote.vue'

const emit = defineEmits<{ created: [businessId: string] }>()
const name = ref('')
const isMade = ref(false)
const problem = ref('')
const isSaving = ref(false)
// The phone's narrower field takes the short placeholder.
const placeholder = isPhoneScreen() ? 'businesses.namePlaceholderShort' : 'businesses.namePlaceholder'

async function create(): Promise<void> {
  problem.value = ''
  isMade.value = false
  isSaving.value = true
  try {
    const made = await postJson<{ business_id: string }>('/api/businesses', { name: name.value.trim() })
    name.value = ''
    isMade.value = true
    emit('created', made.business_id)
  } catch (error) {
    problem.value = failureMessage(error, 'businesses.failed')
  } finally {
    isSaving.value = false
  }
}
</script>

<template>
  <section
    class="flex flex-col gap-2.5 rounded-[22px] bg-pattern-brand p-4 text-on-brand md:gap-3 md:rounded-3xl md:px-6 md:py-[22px]"
  >
    <label for="new-business" class="kicker text-on-brand-muted!">{{ $t('businesses.make') }}</label>
    <form class="m-0 flex items-center gap-2 md:gap-2.5" @submit.prevent="create">
      <input
        id="new-business"
        v-model="name"
        class="field h-[46px] min-w-0 flex-1 rounded-2xl border-0 md:h-[50px] md:text-base"
        :placeholder="$t(placeholder)"
        data-test="business-name"
      />
      <button
        class="btn btn-plum md:px-7"
        :class="problem ? 'yb-breathe' : ''"
        :disabled="!name.trim() || isSaving"
        :aria-busy="isSaving"
        data-test="business-make"
      >
        {{ $t('businesses.makeIt') }}
      </button>
    </form>
    <ProblemNote v-if="problem" :text="problem" />
    <span
      v-else-if="isMade"
      class="ok-rise flex items-start gap-2 text-sm leading-[1.4] font-semibold text-(--color-mint)"
      role="status"
    >
      <span class="grid size-5 shrink-0 place-items-center rounded-full bg-(--color-teal) text-on-gold">
        <Check class="ok-draw size-3" aria-hidden="true" />
      </span>
      {{ $t('businesses.made') }}
    </span>
    <span v-else class="text-[13px] leading-[1.4] text-on-brand-muted md:text-sm">{{
      $t('businesses.approvalNote')
    }}</span>
  </section>
</template>
