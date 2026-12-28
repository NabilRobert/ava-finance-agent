<script setup lang="ts">
// An announcement's kind, to tap (D142): one radio card each, its name over what it does
// (only the bell, or the chats too), so the choice that messages everyone is never hidden
// off the side of a phone's screen. Native radios inside, as LengthPicker's, so arrow keys
// move between them and a screen reader reads one group. Stacked on a phone, in a row from
// a tablet.
import { useId } from 'vue'
import { ANNOUNCEMENT_KINDS, type AnnouncementKind } from '@/lib/announcements'

const kind = defineModel<AnnouncementKind>({ required: true })
const group = useId()
</script>

<template>
  <fieldset class="m-0 flex flex-col gap-1.5 border-0 p-0" data-test="kind-picker">
    <legend class="field-label mb-1.5 p-0">{{ $t('announcements.form.kind') }}</legend>
    <div class="grid gap-2 md:grid-cols-3">
      <label
        v-for="choice in ANNOUNCEMENT_KINDS"
        :key="choice"
        class="flex cursor-pointer flex-col gap-0.5 rounded-2xl border-2 px-3 py-2.5 transition-colors duration-(--dur-ui) has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
        :class="choice === kind ? 'border-brand bg-brand text-on-brand' : 'border-line bg-page hover:bg-sunk'"
        :data-test="`kind-${choice}`"
      >
        <input v-model="kind" type="radio" :name="group" :value="choice" class="sr-only" />
        <span class="font-semibold">{{ $t(`announcements.kinds.${choice}`) }}</span>
        <span class="text-sm" :class="choice === kind ? 'text-on-brand-muted' : 'text-muted'">{{
          $t(`announcements.kindNotes.${choice}`)
        }}</span>
      </label>
    </div>
  </fieldset>
</template>
