// "What's new": each release's changes, newest first, and whether this browser has shown
// the newest yet. The words live in i18n/*/whatsnew.ts under whatsNew.releases.<id>.<key>;
// a release here is its id and the icon of each change. Shown once per browser after an
// update (AppShell), and any time from "What's new" in the side menu or the More page.
import type { Component } from 'vue'
import { reactive } from 'vue'
import { CalendarClock, CheckCheck, Clock, Palette, WalletCards } from 'lucide-vue-next'
import { saveSeenRelease, seenRelease } from './preferences'

export interface ReleaseChange {
  key: string // whatsNew.releases.<release>.<key>.title and .note
  icon: Component
}

export interface Release {
  id: string // the day it shipped, "2026-12-08"; newer sorts later
  changes: ReleaseChange[]
}

export const RELEASES: Release[] = [
  {
    id: '2026-12-08',
    changes: [
      { key: 'dates', icon: CalendarClock },
      { key: 'confirm', icon: CheckCheck },
      { key: 'card', icon: WalletCards },
      { key: 'times', icon: Clock },
      { key: 'theme', icon: Palette },
    ],
  },
]

export const LATEST: Release = RELEASES[0]!

export const whatsNew = reactive({ isOpen: false })

export function openWhatsNew(): void {
  whatsNew.isOpen = true
}

// Closing marks the newest release as shown, however it was opened.
export function closeWhatsNew(): void {
  whatsNew.isOpen = false
  saveSeenRelease(LATEST.id)
}

// Opens it once after an update: when this browser hasn't shown the newest release yet.
export function showIfNew(): void {
  if (seenRelease() !== LATEST.id) openWhatsNew()
}
