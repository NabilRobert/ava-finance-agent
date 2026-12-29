// Who is signed in, and which business (if any) they are acting for, shared by every view.

import { reactive } from 'vue'
import { switchLang, takeOfferedLangs } from '@/i18n'
import { deleteJson, getJson, postJson, setCsrfToken } from './api'
import { keepCodeStep } from './codeStep'
import type { Currency } from './money'
import { hasSavedLang } from './preferences'
import type { Business, Me } from './types'

export const session = reactive({
  me: null as Me | null,
  businesses: [] as Business[],
  // null: the person's own entries; otherwise a business they are an approved member of.
  businessId: null as string | null,
  // The Rp / ¥ switch's pick (D39); null follows the person's home currency.
  currency: null as Currency | null,
})

// What a page keeps for the signed-in person (the Google Sheet card's state, say), forgotten
// once nobody is: signing out only swaps the page, so the next person in this tab must never
// see the last one's.
const forgetters: (() => void)[] = []

export function forgetOnSignOut(forget: () => void): void {
  forgetters.push(forget)
}

function forgetThePerson(): void {
  // The business switch and the Rp / ¥ pick were the last person's: the next one starts
  // on their own entries, or they'd read a business they're not in.
  Object.assign(session, { businesses: [], businessId: null, currency: null })
  for (const forget of forgetters) forget()
}

// The languages Ava offers (D154), then the person's own: a language chosen in the setup on
// Telegram (D43) is used here too, unless this browser already has one of its own.
function useLanguagesOf(me: Me): void {
  if (me.languages && me.fallback_language) takeOfferedLangs(me.languages, me.fallback_language)
  if (me.language && !hasSavedLang()) switchLang(me.language)
}

export async function loadMe(): Promise<void> {
  const me = await getJson<Me>('/api/me')
  session.me = me
  if (!me.signed_in)
    forgetThePerson() // signed out elsewhere, or the session ran out
  // Signed in, maybe from another tab: a code step this tab kept would reopen on a later
  // sign-out, naming the old address to whoever uses the tab next (bug 99).
  else keepCodeStep(null)
  if (me.csrf_token) setCsrfToken(me.csrf_token)
  useLanguagesOf(me)
  // Until the current terms are accepted, and while a deletion is pending, Yosan refuses
  // every read, businesses included (D35).
  if (me.signed_in && me.status === 'approved' && !me.needs_agreement && !me.delete_after) await loadBusinesses()
}

export async function loadBusinesses(): Promise<void> {
  const answer = await getJson<{ businesses: Business[] }>('/api/businesses')
  session.businesses = answer.businesses
}

export function usableBusinesses(): Business[] {
  return session.businesses.filter((b) => b.business_status === 'approved' && b.membership_status === 'approved')
}

// Ends the web session; the caller then reloads the session, which shows sign-in.
export async function signOut(): Promise<void> {
  await postJson('/api/logout')
  forgetThePerson()
}

// Cancels a web sign-up that hasn't connected a chat (bug 111): Ava frees its email and ends
// its sessions, this one included; the caller then reloads the session, which shows sign-in.
export async function cancelSignUp(): Promise<void> {
  await deleteJson('/api/signup')
  forgetThePerson()
}

// A refusal because the account is frozen (D102) in a tab opened before the Freeze: load
// /api/me again, so the banner shows and Add and Ask close (bug 106). Fire and forget:
// if it fails, the refusal was still told in words.
export function catchUpOnFreeze(reason: string): void {
  if (reason !== 'frozen' || session.me?.is_frozen === true) return
  loadMe().catch(() => undefined)
}
