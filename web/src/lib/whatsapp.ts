// Connecting WhatsApp from the web (D71, W3): what Account's WhatsApp row reads and sends,
// through the web back end (src/web/routes/whatsapp.py). Yosan makes the code and the wa.me
// link; the row only shows them and asks again until the chat's "YA" has connected it.
// Yosan's plain chat link is public too, for the signed-out pages' "Chat on WhatsApp".
import { computed, onMounted, ref, type ComputedRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { deleteJson, getJson, postJson } from '@/lib/api'

export interface WhatsAppChat {
  is_on: boolean // Yosan has a WhatsApp number
  chat_link: string | null // https://wa.me/<number>, nothing typed; null while WhatsApp is off
}

export interface WhatsAppState extends WhatsAppChat {
  connected_at: string | null // null while this person has no WhatsApp connected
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

// The link that opens Yosan's chat with a greeting typed in, for someone new (the sign-in page,
// the public About); null while Yosan has no WhatsApp number or it can't be read, so nothing
// about WhatsApp shows. A greeting, not an amount, so the chat answers with its newcomer guide.
export function useWhatsAppGreeting(): ComputedRef<string | null> {
  const { t } = useI18n()
  const chatLink = ref<string | null>(null)
  onMounted(async () => {
    try {
      chatLink.value = (await readWhatsAppChat()).chat_link
    } catch {
      chatLink.value = null // sign-in goes on without WhatsApp
    }
  })
  return computed(() => (chatLink.value ? withTypedText(chatLink.value, t('whatsapp.chat.greeting')) : null))
}

export function isExpired(code: ConnectCode, now: Date = new Date()): boolean {
  return now >= new Date(code.expires_at)
}
