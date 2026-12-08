// The web app's entry point: the font, the saved theme and look, the language, the router, then App.vue.
import { createApp } from 'vue'
import '@fontsource/source-serif-4/400.css'
import '@fontsource/source-serif-4/400-italic.css'
import '@fontsource/source-serif-4/600.css'
import '@fontsource/source-serif-4/600-italic.css'
// MOT's headings (theme-mot.css). The browser downloads it only when a heading uses it.
import '@fontsource/alfa-slab-one/400.css'
import App from './App.vue'
import { i18n } from './i18n'
import { applyStyle, applyTheme, savedLang, savedStyle, savedTheme } from './lib/preferences'
import { createAvaRouter } from './router'
import './style.css'

applyTheme(savedTheme())
applyStyle(savedStyle())
document.documentElement.lang = savedLang()
createApp(App).use(i18n).use(createAvaRouter()).mount('#app')
