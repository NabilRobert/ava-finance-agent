<script setup lang="ts">
// Choosing a Yosan username (D144), after the agreement and before the first setup: the box
// comes filled with a free suggestion, so one tap does it. The only way past is saving;
// the way out is signing out. It never shuts anyone out: if the suggestion can't load or
// Ava doesn't answer the save, `unavailable` lets them in for this page load, and they're
// asked again next visit. Too many tries isn't that: the box says so and keeps the name.
import { ArrowRight } from 'lucide-vue-next'
import { onMounted, ref } from 'vue'
import { signOut } from '@/lib/session'
import { useUsernameCheck } from '@/lib/useUsernameCheck'
import { loadUsername, saveUsername } from '@/lib/usernames'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import UsernameField from '@/components/ui/UsernameField.vue'
import WelcomeLayout from '@/components/signin/WelcomeLayout.vue'
import SetupSteps from './SetupSteps.vue'

const emit = defineEmits<{ done: []; unavailable: [] }>()
const name = ref('')
const isLoaded = ref(false)
const isSaving = ref(false)
const { checked, isChecking, showRefusal } = useUsernameCheck(name)

onMounted(async () => {
  try {
    const state = await loadUsername()
    name.value = state.username ?? state.suggestion
    isLoaded.value = true
  } catch {
    emit('unavailable')
  }
})

async function save(): Promise<void> {
  isSaving.value = true
  try {
    const saved = await saveUsername(name.value)
    if (!showRefusal(saved)) emit('done')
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
      <UsernameField v-model="name" :checked="checked" :is-checking="isChecking" :disabled="!isLoaded || isSaving" />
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
