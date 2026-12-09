// The web app's entry point: the font, the saved theme and look, the language, the router, then
// App.vue. The saved theme's tokens and the saved language load first, so nothing flashes.
import { createApp } from 'vue'
import './fonts'
import App from './App.vue'
import { i18n, showSavedLanguage } from './i18n'
import { applyStyle, applyTheme, savedLang, savedStyle, savedTheme } from './lib/preferences'
import { loadStyle } from './lib/themes'
import { createAvaRouter } from './router'
import './style.css'

applyTheme(savedTheme())
await Promise.all([loadStyle(savedStyle()), showSavedLanguage()])
applyStyle(savedStyle())
document.documentElement.lang = savedLang()
createApp(App).use(i18n).use(createAvaRouter()).mount('#app')
