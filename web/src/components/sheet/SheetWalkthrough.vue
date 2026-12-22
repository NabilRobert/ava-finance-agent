<script setup lang="ts">
// Connecting a sheet, one step at a time, for people new to Google Sheets (boards
// SheetWalkIntro, SheetWalk1–4, SheetWalkChecking, SheetWalkRefused): an intro, then "Langkah 2
// dari 4" with a progress bar, a picture of the part of Google's screen to look at, the
// numbered "do this" lines (Google's button names in bold) and the step's own control, Kembali
// and Sudah, lanjut. Step 4 checks the pasted link with the browser's theme. A refusal goes
// back to the step that fixes it (lib/sheetWalk.ts) and says what went wrong on top; once
// fixed, "Sudah, periksa lagi" checks the same link. The code is made when step 3 shows, so
// its 30 minutes start when the person needs it.
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Copy,
  ExternalLink,
  Monitor,
  RotateCw,
  Search,
  Smartphone,
} from 'lucide-vue-next'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useBusyAction } from '@/lib/busyAction'
import { savedStyle } from '@/lib/preferences'
import { SHEETS_NEW, checkLink, ensureCode, minutesLeft, sheetState, type SheetProblem } from '@/lib/sheet'
import { REFUSAL_STEP, WALK_PAGES, WALK_STEPS, boldParts, canRecheck, type WalkStep } from '@/lib/sheetWalk'
import BusyLabel from '@/components/ui/BusyLabel.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'
import StepList from '@/components/ui/StepList.vue'
import SheetWalkPicture from './SheetWalkPicture.vue'

const TICK_MS = 30 * 1000 // the minutes left are shown whole, so twice a minute is enough
const INTRO = 0

defineProps<{ address: string }>()
const emit = defineEmits<{ connected: [] }>()
const { t, tm } = useI18n()
const step = ref<WalkStep | typeof INTRO>(INTRO)
const refusal = ref<SheetProblem | null>(null)
const link = ref('')
const isCopied = ref(false)
const heading = ref<HTMLElement | null>(null)
const now = ref(new Date())
const { isBusy, problem, run } = useBusyAction()
let ticking: ReturnType<typeof setInterval> | undefined

const page = computed(() => (step.value === INTRO ? null : WALK_PAGES[step.value]))
const lines = computed(() =>
  page.value ? (tm(`sheet.walk.pages.${page.value.key}.lines`) as string[]).map((title) => ({ title })) : [],
)
const plan = computed(() => (tm('sheet.walk.intro.planItems') as string[]).map((title) => ({ title })))
const code = computed(() => sheetState.code)
const minutes = computed(() => (code.value ? minutesLeft(code.value.expires_at, now.value) : 0))
const isRecheck = computed(() => refusal.value !== null && canRecheck(refusal.value))

function go(to: WalkStep | typeof INTRO): void {
  refusal.value = null
  step.value = to
}

async function check(): Promise<void> {
  refusal.value = null
  await run(async () => {
    const answer = await checkLink(link.value.trim(), savedStyle())
    if (answer.status === 'connected') {
      emit('connected')
      return
    }
    step.value = REFUSAL_STEP[answer.problem]
    refusal.value = answer.problem
  })
  now.value = new Date()
}

function forward(): void {
  if (isRecheck.value || step.value === WALK_STEPS) void check()
  else go((step.value + 1) as WalkStep)
}

// A browser may refuse the clipboard: the address is then selected, to copy by hand.
async function copyAddress(event: Event, text: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(text)
    isCopied.value = true
  } catch {
    const field = (event.currentTarget as HTMLElement).previousElementSibling
    if (field) window.getSelection()?.selectAllChildren(field)
  }
}

async function newCode(): Promise<void> {
  await run(() => ensureCode(true))
  now.value = new Date()
}

// Each new step is announced from its heading, and the code is made when step 3 shows.
watch(step, async (shown) => {
  if (shown === 3) void run(() => ensureCode())
  await nextTick()
  heading.value?.focus()
})

onMounted(() => (ticking = setInterval(() => (now.value = new Date()), TICK_MS)))
onBeforeUnmount(() => clearInterval(ticking))
</script>

<template>
  <div class="flex flex-col gap-4" data-test="sheet-walk">
    <ProblemNote v-if="refusal" :text="t(`sheet.walk.refused.${refusal}`)" data-test="walk-refusal" />
    <ProblemNote v-else-if="problem" :text="problem" />
    <template v-if="!page">
      <h3 ref="heading" tabindex="-1" class="m-0 font-display text-[22px] leading-tight outline-none">
        {{ $t('sheet.walk.intro.title') }}
      </h3>
      <p class="m-0 text-[15px] leading-normal">{{ $t('sheet.walk.intro.text') }}</p>
      <p class="m-0 flex items-start gap-2 text-[13px] leading-[1.45] text-muted">
        <Monitor class="mt-px size-4 shrink-0" aria-hidden="true" />{{ $t('sheet.walk.intro.computer') }}
      </p>
      <div class="flex flex-col gap-3 rounded-2xl bg-sunk px-4 py-3.5">
        <span class="kicker">{{ $t('sheet.walk.intro.plan') }}</span>
        <StepList :steps="plan" plain />
      </div>
      <button type="button" class="btn btn-primary" data-test="walk-start" @click="go(1)">
        {{ $t('sheet.walk.start') }}<ArrowRight class="size-[18px]" aria-hidden="true" />
      </button>
    </template>
    <template v-else>
      <div class="flex flex-col gap-2">
        <span class="text-[13px] font-bold text-muted" data-test="walk-progress">{{
          $t('sheet.walk.stepOf', { n: step, total: WALK_STEPS })
        }}</span>
        <span class="flex gap-1.5" aria-hidden="true">
          <span
            v-for="segment in WALK_STEPS"
            :key="segment"
            class="h-2 flex-1 rounded"
            :class="segment < step ? 'bg-brand' : segment === step ? 'bg-gold' : 'bg-sunk'"
          />
        </span>
      </div>
      <h3 ref="heading" tabindex="-1" class="m-0 font-display text-[22px] leading-tight outline-none">
        {{ $t(`sheet.walk.pages.${page.key}.title`) }}
      </h3>
      <SheetWalkPicture :kind="page.picture" :address="address" :code="code?.code ?? ''" />
      <StepList :steps="lines" plain>
        <template v-for="(line, index) in lines" :key="index" #[`title-${index+1}`]>
          <template v-for="(part, partIndex) in boldParts(line.title)" :key="partIndex">
            <b v-if="part.isBold">{{ part.text }}</b
            ><template v-else>{{ part.text }}</template>
          </template>
        </template>
        <template v-if="page.control" #[`step-${page.control.line}`]>
          <span v-if="page.control.kind === 'address'" class="flex flex-col items-start gap-2">
            <code
              class="self-stretch rounded-xl bg-sunk px-3 py-2.5 font-mono text-[13px] leading-[1.45] font-semibold break-all"
              data-test="sheet-address"
              >{{ address }}</code
            >
            <button
              type="button"
              class="btn btn-sm btn-quiet"
              data-test="copy-address"
              @click="copyAddress($event, address)"
            >
              <component :is="isCopied ? Check : Copy" class="size-4" aria-hidden="true" />{{
                isCopied ? $t('sheet.steps.copied') : $t('sheet.steps.copy')
              }}
            </button>
          </span>
          <span v-else-if="page.control.kind === 'code'" class="flex flex-col items-start gap-1.5">
            <code
              v-if="code"
              class="rounded-[14px] bg-sunk px-4 py-2 font-mono text-[28px] leading-[1.2] font-bold tracking-[0.16em]"
              :aria-label="$t('sheet.steps.codeLabel', { spelled: code.code.split('').join(' ') })"
              data-test="sheet-code"
              >{{ code.code }}</code
            >
            <span v-if="code && minutes > 0" class="text-[13px] text-muted">{{
              $t('sheet.steps.expiresIn', { n: minutes })
            }}</span>
            <span v-else-if="code" class="flex flex-wrap items-center gap-2.5 text-[13px] text-muted"
              >{{ $t('sheet.steps.expired') }}
              <button type="button" class="btn btn-sm btn-quiet" data-test="new-code" @click="newCode">
                <RotateCw class="size-4" aria-hidden="true" />{{ $t('sheet.steps.newCode') }}
              </button></span
            >
          </span>
          <input
            v-else
            v-model="link"
            type="url"
            class="field w-full min-w-0"
            :class="refusal ? 'border-2 border-neg' : ''"
            placeholder="https://docs.google.com/…"
            :aria-label="$t('sheet.steps.link')"
            :aria-invalid="refusal !== null"
            data-test="sheet-link"
            @keydown.enter.prevent="check"
          />
        </template>
      </StepList>
      <a
        v-if="step === 1"
        :href="SHEETS_NEW"
        target="_blank"
        rel="noopener noreferrer"
        class="btn btn-quiet no-underline"
        data-test="open-new-sheet"
        >{{ $t('sheet.walk.newSheet') }}<ExternalLink class="size-[18px]" aria-hidden="true"
      /></a>
      <p v-if="page.hasAppHint" class="m-0 flex items-start gap-2 text-[13px] leading-[1.45] text-muted">
        <Smartphone class="mt-px size-4 shrink-0" aria-hidden="true" />{{ $t(`sheet.walk.pages.${page.key}.app`) }}
      </p>
      <div class="flex items-center gap-2.5">
        <button
          v-if="step > 1"
          type="button"
          class="btn bg-transparent px-3 font-bold text-muted"
          data-test="walk-back"
          @click="go((step - 1) as WalkStep)"
        >
          <ArrowLeft class="size-[18px]" aria-hidden="true" />{{ $t('sheet.walk.back') }}
        </button>
        <button
          type="button"
          class="btn btn-primary flex-1"
          :disabled="isBusy || (step === WALK_STEPS && !link.trim())"
          :aria-busy="isBusy"
          data-test="walk-forward"
          @click="forward"
        >
          <template v-if="isRecheck"
            ><RotateCw class="size-[18px]" aria-hidden="true" />{{ $t('sheet.walk.recheck') }}</template
          >
          <BusyLabel
            v-else-if="step === WALK_STEPS"
            :busy="isBusy"
            :label="$t('sheet.steps.check')"
            :busy-label="$t('sheet.steps.checking')"
            ><Search class="size-[18px]" aria-hidden="true"
          /></BusyLabel>
          <template v-else>{{ $t('sheet.walk.next') }}<ArrowRight class="size-[18px]" aria-hidden="true" /></template>
        </button>
      </div>
      <p v-if="isBusy && step === WALK_STEPS" class="m-0 text-center text-sm text-muted">
        {{ $t('sheet.walk.checkingNote') }}
      </p>
    </template>
  </div>
</template>
