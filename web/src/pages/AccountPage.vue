<script setup lang="ts">
// The person's settings: language and light or dark for this browser, signing out, and
// deleting everything Ava keeps about them (with 3 days to undo).
import { LogOut, Send, Trash2, Undo2 } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { switchLang } from '@/i18n'
import { deleteJson, postJson } from '@/lib/api'
import { applyTheme, savedTheme, type Lang, type Theme } from '@/lib/preferences'
import SegmentedControl from '@/components/SegmentedControl.vue'

const emit = defineEmits<{ 'signed-out': [] }>()
const { t, locale } = useI18n()
const theme = ref<Theme>(savedTheme())
const lang = computed<Lang>({ get: () => locale.value as Lang, set: switchLang })
const note = ref('')
const langs = [
  { value: 'id' as Lang, label: 'Indonesia' },
  { value: 'en' as Lang, label: 'English' },
]
const themes = computed(() =>
  (['device', 'light', 'dark'] as Theme[]).map((value) => ({ value, label: t(`account.themes.${value}`) })),
)

function pickTheme(value: Theme): void {
  theme.value = value
  applyTheme(value)
}

async function signOut(): Promise<void> {
  await postJson('/api/logout')
  emit('signed-out')
}

async function deleteMyData(): Promise<void> {
  if (!window.confirm(t('account.deleteConfirm'))) return
  const answer = await postJson<{ delete_after: string }>('/api/deletion')
  note.value = t('account.deleting', { date: answer.delete_after.slice(0, 10) })
}

async function undo(): Promise<void> {
  try {
    await deleteJson('/api/deletion')
    note.value = t('account.undone')
  } catch {
    note.value = t('account.nothingToUndo')
  }
}
</script>

<template>
  <div class="grid gap-8 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] lg:gap-11">
    <div class="flex flex-col gap-5">
      <span class="flex w-fit items-center gap-2 rounded-xs bg-sunk px-2 py-0.5 text-[13px] text-muted">
        <Send class="size-3.5" aria-hidden="true" />{{ $t('shell.telegram') }}
      </span>
      <div class="flex flex-col">
        <div class="flex flex-wrap items-center gap-4 border-t border-line py-3.5">
          <span class="flex flex-1 flex-col">
            <span class="text-[17px]">{{ $t('account.language') }}</span>
            <span class="text-sm text-muted">{{ $t('account.languageNote') }}</span>
          </span>
          <SegmentedControl v-model="lang" :options="langs" :label="$t('account.language')" />
        </div>
        <div class="flex flex-wrap items-center gap-4 border-t border-line py-3.5">
          <span class="flex flex-1 flex-col">
            <span class="text-[17px]">{{ $t('account.theme') }}</span>
            <span class="text-sm text-muted">{{ $t('account.themeNote') }}</span>
          </span>
          <SegmentedControl
            :model-value="theme"
            :options="themes"
            :label="$t('account.theme')"
            @update:model-value="pickTheme"
          />
        </div>
      </div>
      <button class="btn btn-quiet w-fit" @click="signOut">
        <LogOut class="size-4" aria-hidden="true" />{{ $t('common.signOut') }}
      </button>
    </div>
    <section class="flex flex-col gap-3.5 self-start rounded-xs border border-line bg-card p-[22px]">
      <span class="kicker">{{ $t('account.privacy') }}</span>
      <span class="text-xl font-semibold">{{ $t('account.deleteTitle') }}</span>
      <span class="text-[15px] leading-normal text-muted">{{ $t('account.deleteNote') }}</span>
      <div class="flex flex-wrap gap-2">
        <button class="btn btn-danger" @click="deleteMyData">
          <Trash2 class="size-4" aria-hidden="true" />{{ $t('account.deleteButton') }}
        </button>
        <button class="btn btn-quiet" @click="undo">
          <Undo2 class="size-4" aria-hidden="true" />{{ $t('account.undo') }}
        </button>
      </div>
      <p v-if="note" class="m-0" role="status">{{ note }}</p>
    </section>
  </div>
</template>
