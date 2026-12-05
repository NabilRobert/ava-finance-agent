<script setup lang="ts">
// Businesses (D23): the person's businesses with their invite links, making a new one
// (it waits for the admin), and how businesses work.
import { Link } from 'lucide-vue-next'
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { postJson } from '@/lib/api'
import { failureMessage } from '@/lib/failure'
import { loadBusinesses, session } from '@/lib/session'
import type { Business } from '@/lib/types'
import BusyLabel from '@/components/BusyLabel.vue'
import SectionHead from '@/components/SectionHead.vue'
import StepList from '@/components/StepList.vue'

const { t } = useI18n()
const name = ref('')
const links = ref<Record<string, string>>({})
const note = ref('')
const inviting = ref('') // the business whose invite link is being made
const steps = computed(() =>
  (['make', 'invite', 'switch'] as const).map((step) => ({
    title: t(`businesses.steps.${step}`),
    note: t(`businesses.steps.${step}Note`),
  })),
)

function statusOf(business: Business): string {
  if (business.business_status !== 'approved') return t('businesses.waiting')
  if (business.membership_status !== 'approved') return t('businesses.joinPending')
  return ''
}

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

async function invite(businessId: string): Promise<void> {
  inviting.value = businessId
  try {
    const answer = await postJson<{ link: string }>(`/api/businesses/${businessId}/invites`)
    links.value = { ...links.value, [businessId]: answer.link }
  } catch (error) {
    note.value = failureMessage(error)
  } finally {
    inviting.value = ''
  }
}

onMounted(loadBusinesses)
</script>

<template>
  <div class="grid gap-8 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] lg:gap-11">
    <div class="flex flex-col gap-7">
      <section class="flex flex-col gap-2">
        <SectionHead :title="$t('businesses.yours')" />
        <ul class="m-0 list-none p-0">
          <li
            v-for="business in session.businesses"
            :key="business.business_id"
            class="flex flex-col gap-2 border-b border-line py-3"
          >
            <div class="flex flex-wrap items-center justify-between gap-2">
              <span class="text-[17px]"
                >{{ business.name }}
                <span class="text-sm text-muted">· {{ $t(`businesses.${business.role}`) }}</span></span
              >
              <span v-if="statusOf(business)" class="text-sm text-plum-ink">{{ statusOf(business) }}</span>
              <button
                v-else-if="business.role === 'owner'"
                class="btn btn-quiet h-10"
                :disabled="inviting === business.business_id"
                @click="invite(business.business_id)"
              >
                <BusyLabel
                  :busy="inviting === business.business_id"
                  :label="$t('businesses.invite')"
                  :busy-label="$t('loading.inviting')"
                >
                  <Link class="size-4" aria-hidden="true" />
                </BusyLabel>
              </button>
            </div>
            <p v-if="links[business.business_id]" class="m-0 rounded-xs bg-sunk p-3 text-sm break-all">
              {{ $t('businesses.share') }} <code data-test="invite-link">{{ links[business.business_id] }}</code>
            </p>
          </li>
          <li v-if="!session.businesses.length" class="py-3 text-muted">{{ $t('businesses.none') }}</li>
        </ul>
      </section>
      <section class="flex flex-col gap-3">
        <SectionHead :title="$t('businesses.make')" />
        <form class="flex gap-2" @submit.prevent="create">
          <input
            v-model="name"
            class="field min-w-0 flex-1"
            :placeholder="$t('businesses.namePlaceholder')"
            :aria-label="$t('businesses.namePlaceholder')"
            required
          />
          <button class="btn btn-primary">{{ $t('businesses.makeIt') }}</button>
        </form>
        <p v-if="note" class="m-0" role="status">{{ note }}</p>
      </section>
    </div>
    <section class="flex flex-col gap-4 self-start rounded-xs border border-line bg-card p-[22px]">
      <span class="kicker">{{ $t('businesses.how') }}</span>
      <StepList :steps="steps" small />
    </section>
  </div>
</template>
