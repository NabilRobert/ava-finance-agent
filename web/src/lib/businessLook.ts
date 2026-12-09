// How a business the person can use is drawn wherever it's listed (Usaha's rows, the scope
// picker): a shop on the gold tint for an owner, a briefcase on the teal tint for a member.
import { Briefcase, Store } from 'lucide-vue-next'
import type { Component } from 'vue'
import type { Business } from './types'

export interface BusinessLook {
  icon: Component
  swatch: string // Tailwind classes: the tint behind the icon and the icon's colour
}

export function businessLook(role: Business['role']): BusinessLook {
  if (role === 'owner') return { icon: Store, swatch: 'bg-(--cat-gold-tint) text-(--cat-gold-ink)' }
  return { icon: Briefcase, swatch: 'bg-(--cat-teal-tint) text-(--cat-teal-ink)' }
}
