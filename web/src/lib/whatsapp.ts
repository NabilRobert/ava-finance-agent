// Connecting WhatsApp from the web (D71, W3): what Account's WhatsApp row reads and sends,
// through the web back end (src/web/routes/whatsapp.py). Yosan makes the code and the wa.me
// link; the row only shows them and asks again until the chat's "YA" has connected it.
import { deleteJson, getJson, postJson } from '@/lib/api'

export interface WhatsAppState {
  is_on: boolean // Yosan has a WhatsApp number
  connected_at: string | null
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

export function isExpired(code: ConnectCode, now: Date = new Date()): boolean {
  return now >= new Date(code.expires_at)
}
