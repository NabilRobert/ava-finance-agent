// Connecting WhatsApp from the web (D71, W3): what Account's WhatsApp row reads and sends,
// through the web back end (src/web/routes/whatsapp.py). Yosan makes the code and the wa.me
// link; the row only shows them and asks again until the chat's "YA" has connected it.
// Yosan's plain chat link is public too, for the signed-out pages' "Chat on WhatsApp".
import { computed, onMounted, ref, toValue, type ComputedRef, type MaybeRefOrGetter } from 'vue'
import { useI18n } from 'vue-i18n'
import { deleteJson, getJson, postJson } from '@/lib/api'

export interface WhatsAppChat {
  is_on: boolean // Yosan has a WhatsApp number
  chat_link: string | null // https://wa.me/<number>, nothing typed; null while WhatsApp is off
}

export interface WhatsAppState extends WhatsAppChat {
  connected_at: string | null // null while this person has no WhatsApp connected
  is_only_way_in: boolean // no Telegram and no email: Yosan refuses to disconnect it (D118)
  is_only_chat: boolean // no Telegram: it only moves, with its own say-so (bug 138)
  is_move_waiting: boolean // a new number said YA: the one connected now has to send the code
  operator_contact: string | null // whom to ask after losing the old number; null: not set
}

export interface ConnectCode {
  code: string
  message: string // "HUBUNGKAN 482913", what the person sends
  link: string // https://wa.me/<number>?text=<message>
  number: string
  minutes: number
  expires_at: string
}

// How often the row asks whether "YA" has landed while a code waits: quick enough to feel
// live, and at most 75 calls over a code's 5 minutes.
export const CONNECTED_CHECK_MS = 4000

export const readWhatsApp = (): Promise<WhatsAppState> => getJson<WhatsAppState>('/api/whatsapp')
export const newConnectCode = (): Promise<ConnectCode> => postJson<ConnectCode>('/api/whatsapp/code')
export const disconnectWhatsApp = (): Promise<unknown> => deleteJson('/api/whatsapp')
export const readWhatsAppChat = (): Promise<WhatsAppChat> => getJson<WhatsAppChat>('/api/whatsapp/chat')

// Yosan builds every wa.me link (src/ava/whatsapp/connect.py: chat_link); a greeting typed in
// comes from the page's own language, so only WhatsApp's one `text` parameter is added here.
// The plain chat link carries no query of its own. encodeURIComponent writes a space as %20,
// as Yosan's own links do (Python's quote), rather than URLSearchParams' "+".
export function withTypedText(chatLink: string, text: string): string {
  return `${chatLink}?text=${encodeURIComponent(text)}`
}

// A message to send, as the cards that offer one show it: the link, the words and the number.
export type ChatMessage = Pick<ConnectCode, 'link' | 'message' | 'number'>

// `text` typed into Yosan's chat, from the plain chat link (https://wa.me/<number>).
export function messageTo(chatLink: string, text: string): ChatMessage {
  return { link: withTypedText(chatLink, text), message: text, number: new URL(chatLink).pathname.slice(1) }
}

// What "Get a link on WhatsApp" types: the chat takes it in all three languages, so it stays
// right when the page's language isn't the one the person set in the chat.
const SIGN_IN_WORD = 'web'

// The chats Yosan is in, as a sentence in the page's language names them: WhatsApp only while
// Yosan has a number there.
export function useChatNames(hasWhatsApp: MaybeRefOrGetter<boolean>): ComputedRef<string> {
  const { t } = useI18n()
  return computed(() => t(toValue(hasWhatsApp) ? 'whatsapp.chats.both' : 'whatsapp.chats.telegram'))
}

export interface WhatsAppLinks {
  greeting: ComputedRef<string | null> // opens the chat for someone new, a greeting typed in
  signIn: ComputedRef<string | null> // opens it to ask for a sign-in link (D118)
}

// The signed-out pages' links into Yosan's chat, each with its words typed in; null while Yosan
// has no WhatsApp number or it can't be read, so nothing about WhatsApp shows. The first is a
// greeting, not an amount, so the chat answers with its newcomer guide.
export function useWhatsAppLinks(): WhatsAppLinks {
  const { t } = useI18n()
  const chatLink = ref<string | null>(null)
  onMounted(async () => {
    try {
      chatLink.value = (await readWhatsAppChat()).chat_link
    } catch {
      chatLink.value = null // sign-in goes on without WhatsApp
    }
  })
  return {
    greeting: computed(() => chatLink.value && withTypedText(chatLink.value, t('whatsapp.chat.greeting'))),
    signIn: computed(() => chatLink.value && withTypedText(chatLink.value, SIGN_IN_WORD)),
  }
}

export function isExpired(code: ConnectCode, now: Date = new Date()): boolean {
  return now >= new Date(code.expires_at)
}
