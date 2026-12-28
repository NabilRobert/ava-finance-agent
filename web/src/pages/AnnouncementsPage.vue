<script setup lang="ts">
// Admin → Pengumuman (D142): announcements to everyone, newest first. One step at a time: the
// list; the form that writes or edits a draft; and the preview of where it goes, the only
// place Terbitkan is. Saving a draft leads to its preview. Every step has a way back to the
// list. Ava's refusals are said in words (lib/announcements.ts: announcementFailure); a
// publish refused because the draft was edited since loads the preview again, so the admin
// publishes what they last saw. After each action the list loads again. For the admin only
// (pages.ts).
import { onMounted, ref } from 'vue'
import {
  announcementFailure,
  createAnnouncement,
  deleteAnnouncement,
  loadAnnouncements,
  previewOf,
  publishAnnouncement,
  refusalOf,
  takeDownAnnouncement,
  updateAnnouncement,
  type Announcement,
  type AnnouncementBody,
  type AnnouncementPreview as Preview,
} from '@/lib/announcements'
import { useBusyAction } from '@/lib/busyAction'
import AnnouncementCard from '@/components/announcements/AnnouncementCard.vue'
import AnnouncementForm from '@/components/announcements/AnnouncementForm.vue'
import AnnouncementPreview from '@/components/announcements/AnnouncementPreview.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import ProblemNote from '@/components/ui/ProblemNote.vue'
import StatusToast from '@/components/ui/StatusToast.vue'

type Step = { name: 'list' } | { name: 'form'; editing: Announcement | null } | { name: 'preview'; preview: Preview }
type Done = 'saved' | 'published' | 'deleted' | 'takenDown'

const step = ref<Step>({ name: 'list' })
const announcements = ref<Announcement[] | null>(null) // null until the first load
const isLoading = ref(true)
const hasFailed = ref(false)
const done = ref<Done | null>(null)
const { isBusy, problem, run } = useBusyAction(announcementFailure)

async function load(): Promise<void> {
  isLoading.value = true
  hasFailed.value = false
  try {
    announcements.value = await loadAnnouncements()
  } catch {
    hasFailed.value = true
  } finally {
    isLoading.value = false
  }
}

function showList(): void {
  problem.value = ''
  step.value = { name: 'list' }
}

function startForm(editing: Announcement | null): void {
  done.value = null
  problem.value = ''
  step.value = { name: 'form', editing }
}

async function openPreview(announcementId: string): Promise<void> {
  const opened: { preview: Preview | null } = { preview: null }
  const isOpened = await run(async () => {
    opened.preview = await previewOf(announcementId)
  })
  if (isOpened && opened.preview) step.value = { name: 'preview', preview: opened.preview }
}

async function save(body: AnnouncementBody): Promise<void> {
  if (step.value.name !== 'form') return
  const editing = step.value.editing
  const saved: { announcement: Announcement | null } = { announcement: null }
  done.value = null
  const isSaved = await run(async () => {
    saved.announcement = editing
      ? await updateAnnouncement(editing.announcement_id, body)
      : await createAnnouncement(body)
  })
  if (!isSaved || !saved.announcement) return
  done.value = 'saved'
  void load()
  await openPreview(saved.announcement.announcement_id)
}

// Kept on screen with the reason: the refusal's words say the preview was loaded again.
async function reloadPreview(announcementId: string): Promise<void> {
  try {
    step.value = { name: 'preview', preview: await previewOf(announcementId) }
  } catch {
    // The old preview stays; publishing it again is refused the same way, with the same words.
  }
}

async function publish(updatedAt: string): Promise<void> {
  if (step.value.name !== 'preview') return
  const announcementId = step.value.preview.announcement.announcement_id
  let isChanged = false
  done.value = null
  const isPublished = await run(async () => {
    try {
      await publishAnnouncement(announcementId, updatedAt)
    } catch (error) {
      isChanged = refusalOf(error) === 'changed'
      throw error
    }
  })
  if (isChanged) await reloadPreview(announcementId)
  if (!isPublished) return
  done.value = 'published'
  step.value = { name: 'list' }
  await load()
}

// Hapus and Turunkan: the list loads again either way, so one refused because it changed
// meanwhile (not_a_draft, not_live) shows what is true now.
async function actOn(work: () => Promise<unknown>, doneAs: Done): Promise<void> {
  done.value = null
  if (await run(work)) done.value = doneAs
  await load()
}

onMounted(load)
</script>

<template>
  <div class="flex flex-col gap-4">
    <StatusToast v-if="done" :text="$t(`announcements.done.${done}`)" />
    <ProblemNote v-if="problem" :text="problem" />
    <AnnouncementForm
      v-if="step.name === 'form'"
      :announcement="step.editing"
      :busy="isBusy"
      @save="save"
      @cancel="showList"
    />
    <AnnouncementPreview
      v-else-if="step.name === 'preview'"
      :preview="step.preview"
      :busy="isBusy"
      @publish="publish"
      @back="showList"
    />
    <template v-else>
      <button type="button" class="btn btn-primary w-fit" data-test="write" @click="startForm(null)">
        {{ $t('announcements.write') }}
      </button>
      <LoadingBlock v-if="isLoading && !announcements" kind="rows" />
      <ErrorState
        v-else-if="hasFailed && !announcements"
        :title="$t('announcements.loadFailed')"
        :note="$t('announcements.loadFailedNote')"
        @retry="load"
      />
      <EmptyState v-else-if="announcements && announcements.length === 0" :title="$t('announcements.empty')">
        {{ $t('announcements.emptyNote') }}
      </EmptyState>
      <div v-else-if="announcements" class="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <AnnouncementCard
          v-for="announcement in announcements"
          :key="announcement.announcement_id"
          :announcement="announcement"
          :busy="isBusy"
          @edit="startForm(announcement)"
          @preview="openPreview(announcement.announcement_id)"
          @delete="actOn(() => deleteAnnouncement(announcement.announcement_id), 'deleted')"
          @take-down="actOn(() => takeDownAnnouncement(announcement.announcement_id), 'takenDown')"
        />
      </div>
    </template>
  </div>
</template>
