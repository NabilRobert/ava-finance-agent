// Every page of the app, in one list: the router builds its routes from it, and the
// sidebar and the bottom bar show the pages a person may open. An approved person
// sees their own pages; the admin also sees Admin, even while their own account
// waits, so they can approve themselves (D23).

import type { Component } from 'vue'
import {
  Building2,
  ChartColumn,
  Ellipsis,
  House,
  MessageCircle,
  Plus,
  ReceiptText,
  ShieldCheck,
  UserRound,
} from 'lucide-vue-next'

export type Audience = 'approved' | 'admin'

export interface Page {
  name: string
  path: string
  label: string
  icon: Component
  audience: Audience
  load: () => Promise<Component>
}

export const PAGES: Page[] = [
  {
    name: 'home',
    path: '/',
    label: 'Home',
    icon: House,
    audience: 'approved',
    load: () => import('@/pages/HomePage.vue'),
  },
  {
    name: 'entries',
    path: '/entries',
    label: 'Entries',
    icon: ReceiptText,
    audience: 'approved',
    load: () => import('@/pages/EntriesPage.vue'),
  },
  {
    name: 'add',
    path: '/add',
    label: 'Add entry',
    icon: Plus,
    audience: 'approved',
    load: () => import('@/pages/AddPage.vue'),
  },
  {
    name: 'ask',
    path: '/ask',
    label: 'Ask',
    icon: MessageCircle,
    audience: 'approved',
    load: () => import('@/pages/AskPage.vue'),
  },
  {
    name: 'insights',
    path: '/insights',
    label: 'Insights',
    icon: ChartColumn,
    audience: 'approved',
    load: () => import('@/pages/InsightsPage.vue'),
  },
  {
    name: 'businesses',
    path: '/businesses',
    label: 'Businesses',
    icon: Building2,
    audience: 'approved',
    load: () => import('@/pages/BusinessesPage.vue'),
  },
  {
    name: 'admin',
    path: '/admin',
    label: 'Admin',
    icon: ShieldCheck,
    audience: 'admin',
    load: () => import('@/pages/AdminPage.vue'),
  },
  {
    name: 'account',
    path: '/account',
    label: 'Account',
    icon: UserRound,
    audience: 'approved',
    load: () => import('@/pages/AccountPage.vue'),
  },
  {
    name: 'more',
    path: '/more',
    label: 'More',
    icon: Ellipsis,
    audience: 'approved',
    load: () => import('@/pages/MorePage.vue'),
  },
]

// The phone's bottom bar: the everyday pages, with Add as the big middle button.
export const BOTTOM_BAR = ['home', 'entries', 'add', 'ask', 'more']
// Pages the phone reaches through More, and the desktop sidebar lists directly.
export const SIDEBAR_ONLY = ['insights', 'businesses', 'admin', 'account']

export interface Viewer {
  isApproved: boolean
  isAdmin: boolean
}

export function mayOpen(page: Page, viewer: Viewer): boolean {
  return page.audience === 'admin' ? viewer.isAdmin : viewer.isApproved
}

export function pagesFor(viewer: Viewer, names: string[]): Page[] {
  return names
    .map((name) => PAGES.find((page) => page.name === name))
    .filter((page): page is Page => page !== undefined && mayOpen(page, viewer))
}

// Where someone lands who opened a page they can't: Home, or Admin for a waiting admin.
export function landingFor(viewer: Viewer): string {
  return viewer.isApproved ? '/' : '/admin'
}
