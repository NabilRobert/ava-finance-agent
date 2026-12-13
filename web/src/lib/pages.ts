// Every page of the app, in one list: the router builds its routes from it, and the
// sidebar, the bottom bar and More show the pages a person may open. An approved person
// sees their own pages; the admin also sees Admin, even while their own account waits,
// so they can approve themselves (D23). Labels are message keys (src/i18n).

import type { Component } from 'vue'
import {
  Activity,
  BookOpen,
  BriefcaseBusiness,
  ChartColumn,
  Ellipsis,
  House,
  List,
  MessageSquare,
  Plus,
  ShieldCheck,
  UserRound,
} from 'lucide-vue-next'

export type Audience = 'approved' | 'admin'

export interface Page {
  name: string
  path: string
  label: string // a message key, e.g. "nav.home"
  icon: Component
  audience: Audience
  load: () => Promise<Component>
}

function page(name: string, path: string, icon: Component, load: Page['load'], audience: Audience = 'approved'): Page {
  return { name, path, label: `nav.${name}`, icon, audience, load }
}

export const PAGES: Page[] = [
  page('home', '/', House, () => import('@/pages/HomePage.vue')),
  page('entries', '/entries', List, () => import('@/pages/EntriesPage.vue')),
  page('add', '/add', Plus, () => import('@/pages/AddPage.vue')),
  page('ask', '/ask', MessageSquare, () => import('@/pages/AskPage.vue')),
  page('insights', '/insights', ChartColumn, () => import('@/pages/InsightsPage.vue')),
  page('businesses', '/businesses', BriefcaseBusiness, () => import('@/pages/BusinessesPage.vue')),
  page('admin', '/admin', ShieldCheck, () => import('@/pages/AdminPage.vue'), 'admin'),
  page('activity', '/admin/activity', Activity, () => import('@/pages/ActivityPage.vue'), 'admin'),
  page('account', '/account', UserRound, () => import('@/pages/AccountPage.vue')),
  page('about', '/about', BookOpen, () => import('@/pages/AboutPage.vue')),
  page('more', '/more', Ellipsis, () => import('@/pages/MorePage.vue')),
]

// The desktop sidebar, in the design's order; About sits at its foot instead.
export const SIDEBAR = ['home', 'entries', 'add', 'ask', 'insights', 'businesses', 'admin', 'activity', 'account']
// The phone's bottom bar. Ask is the big round button in the middle (BOTTOM_BAR_RAISED);
// adding an entry is a button on a phone's Home instead.
export const BOTTOM_BAR = ['home', 'entries', 'ask', 'insights', 'more']
export const BOTTOM_BAR_RAISED = 'ask'
// What More lists on a phone: adding first, as the bottom bar's middle button is Ask now.
export const MORE = ['add', 'businesses', 'admin', 'activity', 'account', 'about']

export interface Viewer {
  isApproved: boolean
  isAdmin: boolean
}

export function mayOpen(target: Page, viewer: Viewer): boolean {
  return target.audience === 'admin' ? viewer.isAdmin : viewer.isApproved
}

export function pagesFor(viewer: Viewer, names: string[]): Page[] {
  return names
    .map((name) => PAGES.find((candidate) => candidate.name === name))
    .filter((found): found is Page => found !== undefined && mayOpen(found, viewer))
}

// Where someone lands who opened a page they can't: Home, or Admin for a waiting admin.
export function landingFor(viewer: Viewer): string {
  return viewer.isApproved ? '/' : '/admin'
}
