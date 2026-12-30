// Every page of the app, in one list: the router builds its routes from it, and the
// sidebar, the bottom bar and More show the pages a person may open. An approved person
// sees their own pages; the admin also sees Admin, even while their own account waits,
// so they can approve themselves (D23). Labels are message keys (src/i18n).

import type { Component } from 'vue'
import {
  Activity,
  Banknote,
  BookOpen,
  BriefcaseBusiness,
  ChartColumn,
  Ellipsis,
  Gem,
  History,
  House,
  Inbox,
  List,
  Megaphone,
  MessageSquare,
  Package,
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
  page('plan', '/plan', Package, () => import('@/pages/PlanPage.vue')),
  page('admin', '/admin', ShieldCheck, () => import('@/pages/AdminPage.vue'), 'admin'),
  page('activity', '/admin/activity', Activity, () => import('@/pages/ActivityPage.vue'), 'admin'),
  // Opened from Proses Yosan's header, not listed in the navigation (D101).
  page('logs', '/admin/activity/logs', History, () => import('@/pages/LogsPage.vue'), 'admin'),
  page('reports', '/admin/reports', Inbox, () => import('@/pages/ReportsPage.vue'), 'admin'),
  page('payments', '/admin/payments', Banknote, () => import('@/pages/PaymentsPage.vue'), 'admin'),
  page('announcements', '/admin/announcements', Megaphone, () => import('@/pages/AnnouncementsPage.vue'), 'admin'),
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
  'plan',
  'admin',
  'activity',
  'reports',
  'payments',
  'announcements',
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
export const MORE = [
  'add',
  'assets',
  'sheet',
  'businesses',
  'plan',
  'admin',
  'activity',
  'reports',
  'payments',
  'announcements',
  'account',
  'about',
]

export interface Viewer {
  isApproved: boolean
  isAdmin: boolean
  hasAssets?: boolean // switched on (D51): the Assets item shows in the navigation
  hasReports?: boolean // REPORTS_ON (D98): the admin's Reports item shows
  hasPlans?: boolean // PLANS_START_ON has come (D135): Paket shows, and only then opens
  isFrozen?: boolean // paused at their request (D102): Add and Ask close
}

// What a freeze closes: the pages that record or ask. Reading, correcting and deleting stay
// open, as they are the person's rights. A Freeze they asked for (D102) takes the pages away;
// one for not paying (D160) leaves them in the menu and says why on the page (UnpaidClosed).
export type ClosedPage = 'add' | 'ask'
const CLOSED_WHILE_FROZEN: readonly ClosedPage[] = ['add', 'ask']

// The page's name if a freeze closes it; undefined: it stays open.
export function closedWhileFrozen(name: string): ClosedPage | undefined {
  return CLOSED_WHILE_FROZEN.find((closed) => closed === name)
}

// For a link into a page outside the navigation (Home's shortcuts, an empty list's "add"):
// whether it leads anywhere for this person now.
export function isPathOpen(path: string, isFrozen: boolean): boolean {
  const page = PAGES.find((candidate) => candidate.path === path)
  return !(isFrozen && page !== undefined && closedWhileFrozen(page.name))
}

// Pages that don't open at all until their switch is on: Paket before plans start goes to
// Home, as there is nothing to show or pay for yet (D135).
const PAGES_NEEDING_SWITCH: Partial<Record<string, keyof Viewer>> = { plan: 'hasPlans' }

export function mayOpen(target: Page, viewer: Viewer): boolean {
  if (target.audience === 'admin') return viewer.isAdmin
  const neededSwitch = PAGES_NEEDING_SWITCH[target.name]
  if (neededSwitch !== undefined && viewer[neededSwitch] !== true) return false
  return viewer.isApproved && !(viewer.isFrozen === true && closedWhileFrozen(target.name))
}

export function pagesFor(viewer: Viewer, names: string[]): Page[] {
  return names
    .map((name) => PAGES.find((candidate) => candidate.name === name))
    .filter((found): found is Page => found !== undefined && mayOpen(found, viewer))
}

// Pages the navigation lists only once their feature is on: assets, which a person opts into
// (D58; the address still opens before that, and offers to switch them on), and reports,
// which wait for REPORTS_ON (D98).
const SWITCHED_PAGES: Partial<Record<string, keyof Viewer>> = {
  assets: 'hasAssets',
  reports: 'hasReports',
  plan: 'hasPlans',
}

export function listedFor(viewer: Viewer, names: string[]): Page[] {
  return pagesFor(viewer, names).filter((found) => {
    const switchName = SWITCHED_PAGES[found.name]
    return switchName === undefined || viewer[switchName] === true
  })
}

// Where someone lands who opened a page they can't: Home, or Admin for a waiting admin.
export function landingFor(viewer: Viewer): string {
  return viewer.isApproved ? '/' : '/admin'
}
