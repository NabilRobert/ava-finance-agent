<script setup lang="ts">
// Businesses (D23): make one (it waits for the admin), the person's businesses with
// their status and invite links, and how businesses work.
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { postJson } from '@/lib/api'
import { failureMessage } from '@/lib/failure'
import { loadBusinesses, session } from '@/lib/session'
import BusinessRow from '@/components/businesses/BusinessRow.vue'
import SectionHead from '@/components/SectionHead.vue'
import StepList from '@/components/StepList.vue'

const { t } = useI18n()
const name = ref('')
// Making a business is the admin's alone for now; the server refuses anyone else too.
const isAdmin = computed(() => session.me?.is_admin === true)
const note = ref('')
const steps = computed(() =>
  (['make', 'invite', 'switch'] as const).map((step) => ({
    title: t(`businesses.steps.${step}`),
    note: t(`businesses.steps.${step}Note`),
  })),
)

async function create(): Promise<void> {
  try {
    await postJson('/api/businesses', { name: name.value })
    name.value = ''
    note.value = t('businesses.made')
    await loadBusinesses()
  } catch (error) {
    note.value = failureMessage(error, 'businesses.failed')
  }
}

onMounted(loadBusinesses)
</script>

<template>
  <div class="grid gap-8 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] lg:gap-11">
    <div class="flex flex-col gap-7">
      <p v-if="!isAdmin" class="m-0 text-sm text-muted">{{ $t('businesses.adminOnly') }}</p>
      <section v-else class="flex flex-col gap-2.5">
        <span class="kicker max-md:hidden">{{ $t('businesses.make') }}</span>
        <form class="flex gap-2" @submit.prevent="create">
          <input
            v-model="name"
            class="field min-w-0 flex-1 max-md:hidden"
            :placeholder="$t('businesses.namePlaceholder')"
            :aria-label="$t('businesses.make')"
          />
          <input
            v-model="name"
            class="field min-w-0 flex-1 md:hidden"
            :placeholder="$t('businesses.namePlaceholderShort')"
            :aria-label="$t('businesses.make')"
          />
          <button class="btn btn-primary" :disabled="!name.trim()">{{ $t('businesses.makeIt') }}</button>
        </form>
        <span class="text-sm text-muted max-md:hidden">{{ note || $t('businesses.approvalNote') }}</span>
        <span v-if="note" class="text-sm md:hidden" role="status">{{ note }}</span>
      </section>
      <section class="flex flex-col gap-2.5">
        <SectionHead :title="$t('businesses.yours')" />
        <ul class="m-0 list-none overflow-hidden rounded-xs border border-line bg-card p-0">
          <BusinessRow
            v-for="business in session.businesses"
            :key="business.business_id"
            :business="business"
            @problem="note = $event"
          />
          <li v-if="!session.businesses.length" class="px-[18px] py-4 text-muted">{{ $t('businesses.none') }}</li>
        </ul>
      </section>
    </div>
    <section class="flex flex-col gap-4 self-start max-md:hidden">
      <span class="kicker">{{ $t('businesses.how') }}</span>
      <StepList :steps="steps" />
    </section>
  </div>
</template>
