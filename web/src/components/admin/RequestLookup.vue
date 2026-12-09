<script setup lang="ts">
// Look up one request by its id, from a trace, a bug report or a row, whatever its age:
// the page then shows that request's whole story. Clearing it goes back to the list. Its
// label sits beside the field on a desktop (board DesktopActivity), above it on a phone.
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
    <span class="flex flex-wrap items-center gap-2 md:gap-2.5">
      <label for="request-id" class="w-full font-semibold text-muted md:w-auto">{{
        $t('activity.lookup.label')
      }}</label>
      <input
        id="request-id"
        v-model="typed"
        class="field h-10 min-w-0 flex-1 bg-sunk font-mono text-[13px] md:w-[340px] md:flex-none"
        :placeholder="$t('activity.lookup.placeholder')"
        data-test="request-id"
      />
      <button class="btn btn-sm btn-quiet h-10">
        <Search class="size-[15px]" aria-hidden="true" />{{ $t('activity.lookup.go') }}
      </button>
      <button v-if="looking" type="button" class="btn btn-sm btn-quiet h-10" data-test="lookup-clear" @click="clear">
        <X class="size-[15px]" aria-hidden="true" />{{ $t('activity.lookup.clear') }}
      </button>
    </span>
    <span v-if="isBad" class="text-sm text-neg" role="alert">{{ $t('activity.lookup.bad') }}</span>
  </form>
</template>
