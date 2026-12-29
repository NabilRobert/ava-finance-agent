<script setup lang="ts">
// Proses Yosan's filters (boards DesktopActivity, Activity), and the Logs page's (D101): the
// span (#span: Proses Yosan's window, the Logs page's days), the kind of request, the channel
// it came from, one person, one category, only problems, only the AI's questions (D150), and
// reloading. On a desktop they sit
// in a card, with the request lookup under a line. On a phone: the window beside the person,
// then the kind, the channel, the category and the two switches as chips, wrapping rather
// than scrolling so their menus stay whole; the lookup shows when the header's search opens it.
import { RefreshCw } from 'lucide-vue-next'
import type { Channel } from '@/lib/activity'
import type { PickerOption } from '@/components/ui/PickerMenu.vue'
import PickerMenu from '@/components/ui/PickerMenu.vue'
import FilterToggle from './FilterToggle.vue'
import RequestLookup from './RequestLookup.vue'

defineProps<{
  kinds: PickerOption<string>[]
  channels: PickerOption<Channel | ''>[]
  people: PickerOption<string>[]
  categories: PickerOption<string>[]
  isLoading: boolean
  isLookupOpen: boolean // the phone's lookup, opened from the header
}>()
const kind = defineModel<string>('kind', { required: true })
const channel = defineModel<Channel | ''>('channel', { required: true })
const person = defineModel<string>('person', { required: true })
const category = defineModel<string>('category', { required: true })
const onlyProblems = defineModel<boolean>('onlyProblems', { required: true })
const onlyAi = defineModel<boolean>('onlyAi', { required: true })
const lookedUp = defineModel<string>('lookedUp', { required: true })
const emit = defineEmits<{ refresh: [] }>()
</script>

<template>
  <div class="flex flex-col gap-2.5 text-[13px] md:card md:gap-3.5 md:rounded-[22px] md:px-[18px] md:py-4 md:text-sm">
    <div class="flex flex-wrap items-center gap-2 md:gap-2.5">
      <slot name="span" />
      <PickerMenu
        v-model="person"
        class="min-w-0 flex-1 md:order-2 md:flex-none"
        :options="people"
        :label="$t('activity.person')"
      />
      <span class="basis-full md:hidden" aria-hidden="true" />
      <PickerMenu v-model="kind" class="md:order-1" :options="kinds" :label="$t('activity.allKinds')" chip-on-phone />
      <PickerMenu
        v-model="channel"
        class="md:order-1"
        :options="channels"
        :label="$t('activity.allChannels')"
        chip-on-phone
      />
      <PickerMenu
        v-model="category"
        class="md:order-3"
        :options="categories"
        :label="$t('common.category')"
        chip-on-phone
      />
      <FilterToggle v-model="onlyProblems" class="md:order-4" :label="$t('activity.onlyProblems')" />
      <FilterToggle v-model="onlyAi" class="md:order-4" :label="$t('activity.ai.onlyAi')" data-test="only-ai" />
      <button
        class="btn btn-sm btn-quiet h-[42px] max-md:hidden md:order-5 md:ml-auto"
        :disabled="isLoading"
        :aria-busy="isLoading"
        data-test="refresh"
        @click="emit('refresh')"
      >
        <RefreshCw class="size-4" :class="isLoading ? 'animate-spin' : ''" aria-hidden="true" />{{
          $t('activity.refresh')
        }}
      </button>
    </div>
    <RequestLookup
      v-model="lookedUp"
      class="md:border-t md:border-line md:pt-3.5"
      :class="isLookupOpen || lookedUp ? '' : 'max-md:hidden'"
    />
  </div>
</template>
