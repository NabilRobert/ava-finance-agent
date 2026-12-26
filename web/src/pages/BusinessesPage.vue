<script setup lang="ts">
// Businesses (D23; boards Businesses, BusinessesAdmin, BusinessesEmpty, BusinessesSuccess,
// DesktopBusinesses, DesktopBusinessesUser, DesktopBusinessesError): the admin makes one on
// the brand card (approved as it is made, D105), everyone else reads why they can't yet; then the
// person's businesses in one card, the one just made dropping in at the top. On a desktop,
// how businesses work sits in a card beside them.
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { loadBusinesses, session } from '@/lib/session'
import type { Business } from '@/lib/types'
import BusinessCreate from '@/components/businesses/BusinessCreate.vue'
import BusinessRow from '@/components/businesses/BusinessRow.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import NoteBox from '@/components/ui/NoteBox.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'
import StepList from '@/components/ui/StepList.vue'

const { t } = useI18n()
// Making a business is the admin's alone (D105); both servers refuse anyone else too.
const isAdmin = computed(() => session.me?.is_admin === true)
const problem = ref('')
const newId = ref('')
const steps = computed(() =>
  (['make', 'invite', 'switch'] as const).map((step) => ({
    title: t(`businesses.steps.${step}`),
    note: t(`businesses.steps.${step}Note`),
  })),
)
// The business just made first, so it lands where the person is looking.
const businesses = computed<Business[]>(() => {
  const made = session.businesses.filter((business) => business.business_id === newId.value)
  return [...made, ...session.businesses.filter((business) => business.business_id !== newId.value)]
})

async function created(businessId: string): Promise<void> {
  newId.value = businessId
  await loadBusinesses()
}

onMounted(loadBusinesses)
</script>

<template>
  <div class="grid grid-cols-1 items-start gap-[22px] lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] lg:gap-10">
    <div class="flex flex-col gap-[22px] md:gap-7">
      <BusinessCreate v-if="isAdmin" @created="created" />
      <NoteBox
        v-else
        kind="info"
        :text="$t('businesses.adminOnly')"
        class="rounded-[20px] text-muted md:rounded-3xl md:px-[22px] md:py-[18px] md:text-[15px]"
      />
      <section class="flex flex-col gap-2.5 md:gap-3">
        <h2 class="m-0 text-[21px] md:text-[22px]">{{ $t('businesses.yours') }}</h2>
        <ProblemNote v-if="problem" :text="problem" />
        <ul v-if="businesses.length" class="card m-0 list-none overflow-hidden rounded-[22px] p-0 md:rounded-3xl">
          <BusinessRow
            v-for="business in businesses"
            :key="business.business_id"
            :business="business"
            :is-new="business.business_id === newId"
            @problem="problem = $event"
          />
        </ul>
        <EmptyState v-else :title="$t('businesses.none')" />
      </section>
    </div>
    <section class="card flex flex-col gap-[18px] p-6 max-md:hidden">
      <h2 class="kicker m-0">{{ $t('businesses.how') }}</h2>
      <StepList :steps="steps" roomy />
    </section>
  </div>
</template>
