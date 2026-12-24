<script setup lang="ts">
// One person's safety tools on the admin's list (D91): a small menu of what fits them
// (lib/adminPeople.ts: actionsFor). Choosing one only asks: the list shows the confirm
// under the row, and nothing is sent before it.
import { Ellipsis } from 'lucide-vue-next'
import { ref } from 'vue'
import { RESTORING_ACTIONS, type SafetyAction } from '@/lib/adminPeople'

defineProps<{ who: string; actions: SafetyAction[]; busy?: boolean }>()
const emit = defineEmits<{ choose: [action: SafetyAction] }>()
const isOpen = ref(false)

function choose(action: SafetyAction): void {
  isOpen.value = false
  emit('choose', action)
}
</script>

<template>
  <div class="relative">
    <button
      type="button"
      class="grid size-8 place-items-center rounded-full text-muted hover:bg-sunk"
      :aria-label="$t('adminPeople.actionsFor', { who })"
      :aria-expanded="isOpen"
      :disabled="busy"
      data-test="person-actions"
      @click="isOpen = !isOpen"
    >
      <Ellipsis class="size-5" aria-hidden="true" />
    </button>
    <ul
      v-if="isOpen"
      class="card absolute top-9 right-0 z-10 m-0 flex min-w-44 list-none flex-col rounded-2xl p-1.5 shadow-lg"
    >
      <li v-for="action in actions" :key="action">
        <button
          type="button"
          class="w-full rounded-xl px-3 py-2 text-left text-sm font-semibold hover:bg-sunk"
          :class="RESTORING_ACTIONS.includes(action) ? 'text-ink' : 'text-neg'"
          :data-test="`action-${action}`"
          @click="choose(action)"
        >
          {{ $t(`adminPeople.actions.${action}`) }}
        </button>
      </li>
    </ul>
  </div>
</template>
