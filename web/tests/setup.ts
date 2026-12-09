// Every mounted component gets the message files, in English, so tests read the English text.
import { config } from '@vue/test-utils'
import { i18n, loadLanguage } from '@/i18n'

// English and Japanese load on demand in the app; tests switch freely, so both load here.
await Promise.all([loadLanguage('en'), loadLanguage('ja')])
i18n.global.locale.value = 'en'
config.global.plugins = [i18n]
