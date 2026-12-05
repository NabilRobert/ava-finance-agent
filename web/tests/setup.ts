// Every mounted component gets the message files, in English, so tests read the English text.
import { config } from '@vue/test-utils'
import { i18n } from '@/i18n'

i18n.global.locale.value = 'en'
config.global.plugins = [i18n]
