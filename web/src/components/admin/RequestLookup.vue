<script setup lang="ts">
// Look up one request by its id, from a trace, a bug report or a row, whatever its age:
// the page then shows that request's whole story. Clearing it goes back to the list.
import { Search, X } from 'lucide-vue-next'
import { ref } from 'vue'

const UUID = /^[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}$/i

const looking = defineModel<string>({ required: true }) // the request id shown, or ''
const typed = ref(looking.value)
const isBad = ref(false)

function lookUp(): void {
  const id = typed.value.trim()
  isBad.value = !UUID.test(id)
  if (!isBad.value) looking.value = id
}

function clear(): void {
  typed.value = ''
  isBad.value = false
  looking.value = ''
}
</script>

<template>
  <form class="flex flex-col gap-1" data-test="request-lookup" @submit.prevent="lookUp">
    <span class="flex items-center gap-2">
      <input
        v-model="typed"
        class="field h-10 min-w-0 flex-1 font-mono text-sm md:w-[340px] md:flex-none"
        :placeholder="$t('activity.lookup.placeholder')"
        :aria-label="$t('activity.lookup.label')"
        data-test="request-id"
      />
      <button class="btn btn-quiet h-10">
        <Search class="size-4" aria-hidden="true" />{{ $t('activity.lookup.go') }}
      </button>
      <button v-if="looking" type="button" class="btn btn-quiet h-10" data-test="lookup-clear" @click="clear">
        <X class="size-4" aria-hidden="true" />{{ $t('activity.lookup.clear') }}
      </button>
    </span>
    <span v-if="isBad" class="text-sm text-neg" role="alert">{{ $t('activity.lookup.bad') }}</span>
  </form>
</template>
