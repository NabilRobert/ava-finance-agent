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
  Gem,
  House,
  List,
  MessageSquare,
  Plus,
  Sheet,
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

// The About page's name: App.vue shows a public About to anyone without Yosan's pages,
// as the sign-in email links here (its "What is Yosan?").
export const ABOUT = 'about'

export const PAGES: Page[] = [
  page('home', '/', House, () => import('@/pages/HomePage.vue')),
  page('entries', '/entries', List, () => import('@/pages/EntriesPage.vue')),
  page('add', '/add', Plus, () => import('@/pages/AddPage.vue')),
  page('ask', '/ask', MessageSquare, () => import('@/pages/AskPage.vue')),
  page('insights', '/insights', ChartColumn, () => import('@/pages/InsightsPage.vue')),
  page('assets', '/assets', Gem, () => import('@/pages/AssetsPage.vue')),
  page('sheet', '/sheet', Sheet, () => import('@/pages/SheetPage.vue')),
  page('businesses', '/businesses', BriefcaseBusiness, () => import('@/pages/BusinessesPage.vue')),
  page('admin', '/admin', ShieldCheck, () => import('@/pages/AdminPage.vue'), 'admin'),
  page('activity', '/admin/activity', Activity, () => import('@/pages/ActivityPage.vue'), 'admin'),
  page('account', '/account', UserRound, () => import('@/pages/AccountPage.vue')),
  page(ABOUT, '/about', BookOpen, () => import('@/pages/AboutPage.vue')),
  page('more', '/more', Ellipsis, () => import('@/pages/MorePage.vue')),
]

// The desktop sidebar, in the design's order; About sits at its foot instead.
export const SIDEBAR = [
  'home',
  'entries',
  'add',
  'ask',
  'insights',
  'assets',
  'sheet',
  'businesses',
  'admin',
  'activity',
  'account',
]
// The phone's bottom bar. Ask is the big round button in the middle (BOTTOM_BAR_RAISED);
// adding an entry is a button on a phone's Home instead.
export const BOTTOM_BAR = ['home', 'entries', 'ask', 'insights', 'more']
export const BOTTOM_BAR_RAISED = 'ask'
// The id of the place at a page's header's right where the page puts its own buttons (Teleport).
export const PAGE_ACTIONS = 'page-actions'
// What More lists on a phone: adding first, as the bottom bar's middle button is Ask now.
// The Google Sheet has its own item (a decision of 2026-12-17), listed even while assets are
// off: its page then says assets come first.
export const MORE = ['add', 'assets', 'sheet', 'businesses', 'admin', 'activity', 'account', 'about']

export interface Viewer {
  isApproved: boolean
  isAdmin: boolean
  hasAssets?: boolean // switched on (D51): the Assets item shows in the navigation
}

export function mayOpen(target: Page, viewer: Viewer): boolean {
  return target.audience === 'admin' ? viewer.isAdmin : viewer.isApproved
}

export function pagesFor(viewer: Viewer, names: string[]): Page[] {
  return names
    .map((name) => PAGES.find((candidate) => candidate.name === name))
    .filter((found): found is Page => found !== undefined && mayOpen(found, viewer))
}

// Pages the navigation lists only once their opt-in feature is on (D58). Their address still
// opens before that, and offers to switch the feature on.
const OPT_IN_PAGES = ['assets']

export function listedFor(viewer: Viewer, names: string[]): Page[] {
  return pagesFor(viewer, names).filter((found) => viewer.hasAssets || !OPT_IN_PAGES.includes(found.name))
}

// Where someone lands who opened a page they can't: Home, or Admin for a waiting admin.
export function landingFor(viewer: Viewer): string {
  return viewer.isApproved ? '/' : '/admin'
}
