<script setup lang="ts">
// "Matikan Aset?" (board AsetOff, D51): keep the holdings hidden, back as they were when
// switched on again (the default), or delete them, which goes through the delete steps.
import { Archive, PowerOff, Trash2 } from 'lucide-vue-next'
import { ref } from 'vue'
import { GRACE_DAYS } from '@/lib/deletion'
import { DELETE_STEPS } from '@/lib/holdingDeletion'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import OverlayPanel from '@/components/ui/OverlayPanel.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'
import SheetHead from '@/components/ui/SheetHead.vue'

type Choice = 'keep' | 'delete'

defineProps<{ busy: boolean; problem: string }>()
const emit = defineEmits<{ close: []; keep: []; delete: [] }>()
const choice = ref<Choice>('keep')
const CHOICES = [
  { value: 'keep', icon: Archive, title: 'assets.off.keep', note: 'assets.off.keepNote' },
  { value: 'delete', icon: Trash2, title: 'assets.off.delete', note: 'assets.off.deleteNote' },
] as const

function confirm(): void {
  if (choice.value === 'keep') emit('keep')
  else emit('delete')
}
</script>

<template>
  <OverlayPanel :label="$t('assets.off.title')" kind="dialog" @close="emit('close')">
    <div class="flex flex-col gap-4 px-5 pt-3 pb-6 md:p-7">
      <SheetHead :title="$t('assets.off.title')" @close="emit('close')" />
      <p class="m-0 -mt-2 text-[15px] text-muted">{{ $t('assets.off.note') }}</p>
      <div class="flex flex-col gap-2.5" role="radiogroup" :aria-label="$t('assets.off.choices')">
        <button
          v-for="option in CHOICES"
          :key="option.value"
          type="button"
          role="radio"
          :aria-checked="choice === option.value"
          class="flex items-start gap-3 rounded-[18px] border-[1.5px] p-3.5 text-left"
          :class="choice === option.value ? 'border-brand bg-sunk' : 'border-line bg-card'"
          :data-test="`off-${option.value}`"
          @click="choice = option.value"
        >
          <span
            class="grid size-10 shrink-0 place-items-center rounded-full"
            :class="option.value === 'delete' ? 'bg-(--cat-red-tint) text-neg' : 'bg-(--cat-teal-tint) text-pos'"
          >
            <component :is="option.icon" class="size-5" aria-hidden="true" />
          </span>
          <span class="flex flex-col gap-0.5">
            <span class="text-[15px] font-bold">{{ $t(option.title) }}</span>
            <span class="text-[13px] leading-[1.4] text-muted">{{
              $t(option.note, { days: GRACE_DAYS, steps: DELETE_STEPS })
            }}</span>
          </span>
        </button>
      </div>
      <ProblemNote v-if="problem" :text="problem" />
      <div class="flex flex-col gap-2.5">
        <button
          type="button"
          class="btn btn-primary"
          :disabled="busy"
          :aria-busy="busy"
          data-test="confirm-off"
          @click="confirm"
        >
          <PowerOff class="size-[18px]" aria-hidden="true" />
          <BusyLabel :busy="busy" :label="$t('assets.off.button')" :busy-label="$t('assets.off.switching')" />
        </button>
        <button type="button" class="btn btn-quiet" @click="emit('close')">{{ $t('common.cancel') }}</button>
      </div>
    </div>
  </OverlayPanel>
</template>
