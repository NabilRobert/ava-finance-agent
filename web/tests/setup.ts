// Every mounted component gets the message files, in English, so tests read the English text.
import { config, enableAutoUnmount } from '@vue/test-utils'
import { afterEach } from 'vitest'
import { i18n, loadLanguage } from '@/i18n'

// English and Japanese load on demand in the app; tests switch freely, so both load here.
await Promise.all([loadLanguage('en'), loadLanguage('ja')])
i18n.global.locale.value = 'en'
config.global.plugins = [i18n]

// Every mounted component is unmounted when its test ends. A part that loads later (the Ask
// answer is an async chunk) would otherwise mount after the file's page is torn down and fail
// with "window is not defined": a flaky CI run. Unmounted, Vue drops the late chunk.
enableAutoUnmount(afterEach)

// Each test starts with an empty tab: SignIn keeps its code step in sessionStorage
// (lib/codeStep.ts), which would otherwise open the next test on a code page.
afterEach(() => sessionStorage.clear())
