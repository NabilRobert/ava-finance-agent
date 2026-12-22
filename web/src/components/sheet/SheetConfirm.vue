<script setup lang="ts">
// "Ganti sheet?" and "Putuskan sheet?" (boards SheetReplaceConfirm, SheetDisconnectConfirm):
// what happens to the old sheet, the action (brand for Ganti, danger for Putuskan) and
// Batal. Ganti only opens the steps, so only Putuskan is ever busy.
import { Repeat2, Unlink } from 'lucide-vue-next'
import { computed } from 'vue'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import OverlayPanel from '@/components/ui/OverlayPanel.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'
import SheetHead from '@/components/ui/SheetHead.vue'

const props = defineProps<{ kind: 'replace' | 'disconnect'; busy?: boolean; problem?: string }>()
defineEmits<{ close: []; confirm: [] }>()
const isDisconnect = computed(() => props.kind === 'disconnect')
</script>

<template>
  <OverlayPanel :label="$t(`sheet.confirm.${kind}Title`)" kind="dialog" @close="$emit('close')">
    <div class="flex flex-col gap-4 px-5 pt-3 pb-6 md:p-7" :data-test="`sheet-confirm-${kind}`">
      <SheetHead :title="$t(`sheet.confirm.${kind}Title`)" @close="$emit('close')" />
      <p class="m-0 -mt-2 text-[15px] leading-normal text-muted">{{ $t(`sheet.confirm.${kind}Text`) }}</p>
      <ProblemNote v-if="problem" :text="problem" />
      <div class="flex flex-col gap-2.5">
        <button
          type="button"
          class="btn"
          :class="isDisconnect ? 'bg-neg font-bold text-card' : 'btn-primary'"
          :disabled="busy"
          :aria-busy="busy"
          data-test="confirm-sheet"
          @click="$emit('confirm')"
        >
          <BusyLabel
            :busy="busy ?? false"
            :label="$t(`sheet.confirm.${kind}Yes`)"
            :busy-label="$t('sheet.confirm.disconnecting')"
          >
            <component :is="isDisconnect ? Unlink : Repeat2" class="size-[18px]" aria-hidden="true" />
          </BusyLabel>
        </button>
        <button type="button" class="btn btn-quiet" @click="$emit('close')">{{ $t('common.cancel') }}</button>
      </div>
    </div>
  </OverlayPanel>
</template>
