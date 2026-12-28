<script setup lang="ts">
// Home's header on a phone (boards Main, BusinessHome): the brand colour with the theme's
// pattern and a rounded bottom edge. It opens with the greeting row and the bell: while plans
// are on, the notices' bell with its count (D142); before that, What's new, with a dot while a
// release is unseen. Personal: the slot (what's left this month) sits
// under it and the page's tiles overlap the bottom (overlapped). A business: the greeting
// carries the first name, the business's name is the title, and the slot holds the period
// switch and the business card.
import { Bell } from 'lucide-vue-next'
import PageBell from '@/components/bell/PageBell.vue'
import { bell } from '@/lib/bell'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { greetingKey } from '@/lib/dates'
import { firstName } from '@/lib/person'
import { seenRelease } from '@/lib/preferences'
import { LATEST, openWhatsNew, whatsNew } from '@/lib/whatsNew'
import GreetingRow from './GreetingRow.vue'

const props = defineProps<{ name: string | null; isBusiness?: boolean; overlapped?: boolean }>()
const { t } = useI18n()
const greeting = computed(() => {
  const timeOfDay = t(`home.greeting.${greetingKey()}`)
  const shortName = firstName(props.name)
  return props.isBusiness && shortName ? t('home.greetingNamed', { greeting: timeOfDay, name: shortName }) : timeOfDay
})
// Read again whenever What's new closes, so the dot goes once the release has been seen.
const hasUnseen = computed(() => !whatsNew.isOpen && seenRelease() !== LATEST.id)
</script>

<template>
  <div
    class="flex flex-col rounded-b-[32px] bg-pattern-brand px-5 text-on-brand"
    :class="overlapped ? 'gap-[22px] pt-5 pb-[76px]' : 'gap-3 pt-3.5 pb-4'"
  >
    <GreetingRow :name="name" :greeting="greeting" :is-business="isBusiness" on-brand>
      <PageBell v-if="bell.isOn" on-brand />
      <button
        v-else
        type="button"
        class="relative grid size-11 shrink-0 place-items-center rounded-full bg-on-brand/12"
        :aria-label="$t('home.bell')"
        data-test="bell"
        @click="openWhatsNew"
      >
        <Bell class="size-5" aria-hidden="true" />
        <span v-if="hasUnseen" class="absolute top-2.5 right-2.5 size-2 rounded-full bg-gold" data-test="bell-dot" />
      </button>
    </GreetingRow>
    <slot />
  </div>
</template>
