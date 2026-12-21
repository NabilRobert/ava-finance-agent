// Cloudflare Turnstile's script (D74), loaded once and only when an email form shows, so a
// page without email sign-in never contacts Cloudflare. `render=explicit` lets the page
// place each widget itself. The CSP allows this origin (src/web/app.py).

export const TURNSTILE_SCRIPT = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'

export interface TurnstileOptions {
  sitekey: string
  callback: (token: string) => void
  'expired-callback': () => void
  'error-callback': () => void
  appearance: 'interaction-only' // invisible unless Cloudflare needs the person to act
  language: string
}

export interface TurnstileApi {
  render: (element: HTMLElement, options: TurnstileOptions) => string
  reset: (widgetId: string) => void
  remove: (widgetId: string) => void
}

declare global {
  interface Window {
    turnstile?: TurnstileApi
  }
}

let loading: Promise<TurnstileApi> | null = null

export function loadTurnstile(): Promise<TurnstileApi> {
  if (window.turnstile) return Promise.resolve(window.turnstile)
  loading ??= new Promise<TurnstileApi>((resolve, reject) => {
    const script = document.createElement('script')
    script.src = TURNSTILE_SCRIPT
    script.async = true
    script.onload = () => (window.turnstile ? resolve(window.turnstile) : reject(new Error('no turnstile')))
    script.onerror = () => {
      loading = null // a later form may try again
      reject(new Error('turnstile did not load'))
    }
    document.head.appendChild(script)
  })
  return loading
}
