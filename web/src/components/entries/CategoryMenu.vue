<script setup lang="ts">
// The ledger's category menu (board DesktopCategoryMenu): "Pindahkan ke", the categories for
// the entry's kind (each with its round icon, the current one checked), and "Ingat untuk …".
// Picking one saves it at once and closes the menu. It drops in, its items following one
// after another (motion.css: cm-*). From the keyboard: focus starts on the current
// category, arrow keys, Home and End move it, Escape closes.
import QuickAddCategory from '@/components/categories/QuickAddCategory.vue'
import { Check, LoaderCircle } from 'lucide-vue-next'
import { onMounted, ref } from 'vue'
import { categoriesFor, lookOf } from '@/lib/categories'
import { useCategoryMove } from '@/lib/categoryMove'
import type { Entry } from '@/lib/types'
import ProblemNote from '@/components/ui/ProblemNote.vue'
import ToggleSwitch from '@/components/ui/ToggleSwitch.vue'

const props = defineProps<{ entry: Entry; businessId: string | null }>()
const emit = defineEmits<{ changed: [entry: Entry]; close: [] }>()
const { remember, isSaving, problem, moveTo } = useCategoryMove(
  () => props.entry,
  () => props.businessId,
)
const menu = ref<HTMLElement | null>(null)

async function choose(category: string): Promise<void> {
  if (category === props.entry.category) return emit('close')
  const changed = await moveTo(category)
  if (changed) emit('changed', changed)
}

function items(): HTMLElement[] {
  return [...(menu.value?.querySelectorAll<HTMLElement>('[role=menuitemradio]') ?? [])]
}

// Moves the focus by `step` items (wrapping), or to the first or last.
function moveFocus(event: KeyboardEvent): void {
  const all = items()
  const at = all.indexOf(document.activeElement as HTMLElement)
  const moves: Record<string, number> = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: all.length - 1 }
  if (!(event.key in moves)) return
  event.preventDefault()
  all[(moves[event.key]! + all.length) % all.length]?.focus()
}

onMounted(() => (items().find((item) => item.ariaChecked === 'true') ?? items()[0])?.focus())
</script>

<template>
  <div class="fixed inset-0 z-20" aria-hidden="true" @click="emit('close')" />
  <div
    ref="menu"
    class="cm-menu absolute top-10 -left-[11px] z-30 flex w-[280px] flex-col gap-0.5 rounded-[18px] border border-line bg-card p-1.5 shadow-(--shadow-pop)"
    role="menu"
    :aria-label="$t('move.title')"
    :aria-busy="isSaving"
    @keydown="moveFocus"
    @keydown.esc.stop="emit('close')"
  >
    <span class="kicker px-2.5 pt-2 pb-1.5 text-xs!">{{ $t('move.title') }}</span>
    <button
      v-for="(category, index) in categoriesFor(entry.direction)"
      :key="category"
      type="button"
      role="menuitemradio"
      class="flex h-10 shrink-0 items-center gap-2.5 rounded-xl pr-2.5 pl-1.5 text-left text-[15px] hover:bg-sunk focus-visible:bg-gold/16 disabled:opacity-60"
      :class="category === entry.category ? 'bg-sunk font-bold' : 'font-semibold'"
      :style="{ '--i': index }"
      :aria-checked="category === entry.category"
      :disabled="isSaving"
      @click="choose(category)"
    >
      <span
        class="grid size-7 shrink-0 place-items-center rounded-full"
        :style="{ background: lookOf(category).tint, color: lookOf(category).ink }"
        aria-hidden="true"
      >
        <component :is="lookOf(category).icon" class="size-3.5" />
      </span>
      {{ category }}
      <Check v-if="category === entry.category" class="cm-check ml-auto size-4 text-brand-ink" aria-hidden="true" />
    </button>
    <QuickAddCategory class="px-1.5" :direction="entry.direction" :business-id="businessId" @added="choose" />
    <span class="mx-1 my-1.5 h-px bg-line" aria-hidden="true" />
    <div class="flex min-h-11 items-center gap-2.5 px-2.5 text-sm font-semibold">
      <span class="flex-1 leading-[1.3]">{{
        $t('move.remember', { word: entry.transaction_name.toLowerCase() })
      }}</span>
      <LoaderCircle v-if="isSaving" class="size-4 animate-spin text-brand-ink" aria-hidden="true" />
      <ToggleSwitch
        v-model="remember"
        :label="$t('move.remember', { word: entry.transaction_name.toLowerCase() })"
        small-on-phone
      />
    </div>
    <ProblemNote v-if="problem" class="m-1" :text="problem" />
  </div>
</template>
