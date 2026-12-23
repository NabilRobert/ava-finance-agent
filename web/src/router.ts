// The router: one address per page (lib/pages.ts). Who may open what is decided
// by App.vue, which knows who is signed in; the router only maps addresses.
import { createRouter, createWebHistory, type RouterHistory } from 'vue-router'
import { REPORT_PATH } from '@/lib/codeReport'
import { PAGES } from '@/lib/pages'

export const TERMS = 'terms'
export const REPORT = 'report'

export function createAvaRouter(history: RouterHistory = createWebHistory()) {
  return createRouter({
    history,
    routes: [
      ...PAGES.map((page) => ({ name: page.name, path: page.path, component: page.load, meta: { label: page.label } })),
      // Public, outside the app's pages: the agreement anyone may read (D35). App.vue shows it.
      { name: TERMS, path: '/terms', component: () => import('@/pages/TermsPage.vue') },
      // Public too: the code email's "Report it" link (D97). App.vue shows it.
      { name: REPORT, path: REPORT_PATH, component: () => import('@/pages/ReportPage.vue') },
      { path: '/:unknown(.*)*', redirect: '/' },
    ],
  })
}
