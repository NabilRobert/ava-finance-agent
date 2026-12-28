<script setup lang="ts">
// The lengths a sign-up can be, to tap (D135): one radio card each, "1 bulan" over its price,
// in Ava's order, the chosen one in the brand colour as the app's other choices are. Native
// radios inside, so arrow keys move between them and a screen reader reads one group. It
// follows its card's width, not the screen's, as the card sits in Paket's narrower column on a
// wide screen: two a row, all four once there's room.
import { useId } from 'vue'
import { formatMoney } from '@/lib/money'
import { lengthText, type LengthChoice } from '@/lib/plan'

defineProps<{ choices: LengthChoice[] }>()
const months = defineModel<number>({ required: true })
const group = useId()
</script>

<template>
  <fieldset class="@container m-0 flex min-w-0 flex-col gap-1.5 border-0 p-0" data-test="plan-lengths">
    <legend class="field-label mb-1.5 p-0">{{ $t('plan.choose.length') }}</legend>
    <div class="grid grid-cols-2 gap-2 @[26rem]:grid-cols-4">
      <label
        v-for="choice in choices"
        :key="choice.months"
        class="flex min-w-0 cursor-pointer flex-col gap-0.5 rounded-2xl border-2 px-3 py-2 transition-colors duration-(--dur-ui) has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
        :class="choice.months === months ? 'border-brand bg-brand text-on-brand' : 'border-line bg-page hover:bg-sunk'"
        :data-test="`plan-length-${choice.months}`"
      >
        <input v-model="months" type="radio" :name="group" :value="choice.months" class="sr-only" />
        <span class="font-semibold">{{ lengthText(choice.months) }}</span>
        <span class="plain-figure text-sm" :class="choice.months === months ? 'text-on-brand-muted' : 'text-muted'">{{
          formatMoney(choice.amount_minor, choice.currency)
        }}</span>
      </label>
    </div>
  </fieldset>
</template>
