// The router: one address per page (lib/pages.ts). Who may open what is decided
// by App.vue, which knows who is signed in; the router only maps addresses.
import { createRouter, createWebHistory, type RouterHistory } from 'vue-router'
import { PAGES } from '@/lib/pages'

export const TERMS = 'terms'

export function createAvaRouter(history: RouterHistory = createWebHistory()) {
  return createRouter({
    history,
    routes: [
      ...PAGES.map((page) => ({ name: page.name, path: page.path, component: page.load, meta: { label: page.label } })),
      // Public, outside the app's pages: the agreement anyone may read (D35). App.vue shows it.
      { name: TERMS, path: '/terms', component: () => import('@/pages/TermsPage.vue') },
      { path: '/:unknown(.*)*', redirect: '/' },
    ],
  })
}
