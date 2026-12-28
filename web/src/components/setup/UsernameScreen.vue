<script setup lang="ts">
// Choosing a Yosan username (D144), after the agreement and before the first setup: the box
// comes filled with a free suggestion, so one tap does it. The only way past is saving;
// the way out is signing out. It never shuts anyone out: if the suggestion can't load or
// Ava doesn't answer the save, `unavailable` lets them in for this page load, and they're
// asked again next visit.
import { ArrowRight } from 'lucide-vue-next'
import { onMounted, ref, watch } from 'vue'
import { signOut } from '@/lib/session'
import { useUsernameCheck } from '@/lib/useUsernameCheck'
import { loadUsername, saveUsername, type CheckedName, type SavedName } from '@/lib/usernames'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import UsernameField from '@/components/ui/UsernameField.vue'
import WelcomeLayout from '@/components/signin/WelcomeLayout.vue'
import SetupSteps from './SetupSteps.vue'

const emit = defineEmits<{ done: []; unavailable: [] }>()
const name = ref('')
const isLoaded = ref(false)
const isSaving = ref(false)
const { checked, isChecking } = useUsernameCheck(name)
// What the save said, shown in the field until the box changes: it wins over an older
// check, as a name can be taken between the check and the save.
const refused = ref<CheckedName | null>(null)
watch(name, () => (refused.value = null))

onMounted(async () => {
  try {
    const state = await loadUsername()
    name.value = state.username ?? state.suggestion
    isLoaded.value = true
  } catch {
    emit('unavailable')
  }
})

function refusalOf(saved: SavedName): CheckedName | null {
  if (saved.outcome === 'taken' || saved.outcome === 'invalid') {
    return { outcome: saved.outcome, problem: saved.problem, suggestion: saved.suggestion }
  }
  return null // set, same, already set, or a change limit: they have a username
}

async function save(): Promise<void> {
  isSaving.value = true
  try {
    const saved = await saveUsername(name.value)
    refused.value = refusalOf(saved)
    if (!refused.value) emit('done')
  } catch {
    emit('unavailable')
  } finally {
    isSaving.value = false
  }
}

async function leave(): Promise<void> {
  await signOut()
  emit('done')
}
</script>

<template>
  <WelcomeLayout hides-about-link :kicker="$t('username.kicker')" :head="$t('username.head')" compact>
    <template #steps><SetupSteps at="username" /></template>
    <p class="m-0 text-sm leading-normal text-muted">{{ $t('username.intro') }}</p>
    <form class="flex flex-col gap-4" data-test="username" @submit.prevent="save">
      <UsernameField
        v-model="name"
        :checked="refused ?? checked"
        :is-checking="isChecking"
        :disabled="!isLoaded || isSaving"
      />
      <div class="flex flex-col gap-2">
        <button
          type="submit"
          class="btn btn-primary w-full"
          :disabled="!isLoaded || isSaving || name === ''"
          data-test="username-save"
        >
          <BusyLabel :busy="isSaving" :label="$t('username.save')" :busy-label="$t('username.saving')" />
          <ArrowRight v-if="!isSaving" class="size-[18px]" aria-hidden="true" />
        </button>
        <button type="button" class="btn btn-quiet w-full" data-test="username-sign-out" @click="leave">
          {{ $t('username.signOut') }}
        </button>
      </div>
    </form>
  </WelcomeLayout>
</template>
