// The web app's entry point: mounts App.vue with the router.
import { createApp } from 'vue'
import App from './App.vue'
import { createAvaRouter } from './router'
import './style.css'

createApp(App).use(createAvaRouter()).mount('#app')
