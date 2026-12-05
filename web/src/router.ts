// The router: one address per page (lib/pages.ts). Who may open what is decided
// by App.vue, which knows who is signed in; the router only maps addresses.
import { createRouter, createWebHistory, type RouterHistory } from 'vue-router'
import { PAGES } from '@/lib/pages'

export function createAvaRouter(history: RouterHistory = createWebHistory()) {
  return createRouter({
    history,
    routes: [
      ...PAGES.map((page) => ({ name: page.name, path: page.path, component: page.load, meta: { label: page.label } })),
      { path: '/:unknown(.*)*', redirect: '/' },
    ],
  })
}
