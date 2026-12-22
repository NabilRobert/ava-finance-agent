<script setup lang="ts">
// "Mulai dari sini" (board AsetEmpty): three ways to start (the Add form, a message to the
// bot, a debt), a breathing "Tambah" for the first, and that only the person sees them.
import { Lock, Plus } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import StepList from '@/components/ui/StepList.vue'

const emit = defineEmits<{ add: [] }>()
const { t } = useI18n()
const steps = computed(() => [
  { title: t('assets.empty.add'), note: t('assets.empty.addNote') },
  { title: t('assets.empty.bot'), note: t('common.quoted', { text: t('assets.empty.botExample') }) },
  { title: t('assets.empty.owed'), note: t('common.quoted', { text: t('assets.empty.owedExample') }) },
])
</script>

<template>
  <section class="card flex flex-col gap-4 px-[22px] py-5" data-test="assets-empty">
    <h2 class="m-0 text-xl">{{ $t('assets.empty.title') }}</h2>
    <StepList :steps="steps" />
    <button type="button" class="dc-breathe btn btn-plum w-fit" data-test="empty-add" @click="emit('add')">
      <Plus class="size-[18px]" aria-hidden="true" />{{ $t('assets.addLong') }}
    </button>
    <p class="m-0 flex items-start gap-2 text-[13px] leading-[1.45] text-muted">
      <Lock class="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />{{ $t('assets.empty.privacy') }}
    </p>
  </section>
</template>
