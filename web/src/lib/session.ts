// Who is signed in, and which business (if any) they are acting for, shared by every view.

import { reactive } from 'vue'
import { getJson, setCsrfToken } from './api'
import type { Business, Me } from './types'

export const session = reactive({
  me: null as Me | null,
  businesses: [] as Business[],
  // null: the person's own entries; otherwise a business they are an approved member of.
  businessId: null as string | null,
})

export async function loadMe(): Promise<void> {
  const me = await getJson<Me>('/api/me')
  session.me = me
  if (me.csrf_token) setCsrfToken(me.csrf_token)
  if (me.signed_in && me.status === 'approved') await loadBusinesses()
}

export async function loadBusinesses(): Promise<void> {
  const answer = await getJson<{ businesses: Business[] }>('/api/businesses')
  session.businesses = answer.businesses
}

export function usableBusinesses(): Business[] {
  return session.businesses.filter((b) => b.business_status === 'approved' && b.membership_status === 'approved')
}
