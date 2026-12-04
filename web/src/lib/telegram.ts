// What Telegram's login script (https://telegram.org/js/telegram-widget.js) adds to the page.

export interface TelegramLoginUser {
  id: number
  first_name: string
  last_name?: string
  username?: string
  photo_url?: string
  auth_date: number
  hash: string
}

declare global {
  interface Window {
    Telegram?: {
      Login: {
        auth(
          options: { bot_id: string; request_access?: 'write' },
          callback: (user: TelegramLoginUser | false) => void,
        ): void
      }
    }
  }
}
