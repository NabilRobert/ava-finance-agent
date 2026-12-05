// The web app's entry point: mounts App.vue, which decides what a visitor sees.
import { createApp } from 'vue'
import App from './App.vue'
import './style.css'

createApp(App).mount('#app')
