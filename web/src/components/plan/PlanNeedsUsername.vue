<script setup lang="ts">
// The Paket page without a Yosan username (D144): a paid plan needs one, so the admin can
// recognise the payment. The step chooses it right here with the username screen's box
// (UsernameField, checked as it's typed), filled with a free suggestion so one tap does it;
// once saved, `saved` lets the page read Ava again and show the sign-up. A taken name or too
// many tries is said in the box, which keeps the name; only Ava being away is a problem note.
import { onMounted, ref } from 'vue'
import { failureMessage } from '@/lib/failure'
import { useUsernameCheck } from '@/lib/useUsernameCheck'
import { loadUsername, saveUsername } from '@/lib/usernames'
import BusyLabel from '../ui/BusyLabel.vue'
import ProblemNote from '../ui/ProblemNote.vue'
import UsernameField from '../ui/UsernameField.vue'

const emit = defineEmits<{ saved: [] }>()
const name = ref('')
const isLoading = ref(true)
const isSaving = ref(false)
const problem = ref('')
const { checked, isChecking, showRefusal } = useUsernameCheck(name)

// Without the suggestion the box still works: they type a name, and the check and save go on.
onMounted(async () => {
  try {
    const state = await loadUsername()
    if (name.value === '') name.value = state.username ?? state.suggestion
  } catch (error) {
    problem.value = failureMessage(error)
  } finally {
    isLoading.value = false
  }
})

async function save(): Promise<void> {
  isSaving.value = true
  problem.value = ''
  try {
    const saved = await saveUsername(name.value)
    if (!showRefusal(saved)) emit('saved')
  } catch (error) {
    problem.value = failureMessage(error)
  } finally {
    isSaving.value = false
  }
}
</script>

<template>
  <section class="card flex flex-col gap-3.5 rounded-3xl p-[18px] md:p-6" data-test="plan-step-needs_username">
    <h2 class="m-0 text-xl">{{ $t('plan.needsUsername.title') }}</h2>
    <p class="m-0 text-[15px]">{{ $t('plan.needsUsername.note') }}</p>
    <form class="flex flex-col gap-3.5" data-test="plan-username" @submit.prevent="save">
      <UsernameField v-model="name" :checked="checked" :is-checking="isChecking" :disabled="isLoading || isSaving" />
      <ProblemNote v-if="problem" :text="problem" />
      <button
        type="submit"
        class="btn btn-primary w-full md:w-fit"
        :disabled="isLoading || isSaving || name === ''"
        data-test="plan-username-save"
      >
        <BusyLabel :busy="isSaving" :label="$t('username.save')" :busy-label="$t('username.saving')" />
      </button>
    </form>
  </section>
</template>
