import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'
import { keepFontsAsFiles } from './build-rules'

export default defineConfig({
  plugins: [vue(), tailwindcss()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  build: { assetsInlineLimit: keepFontsAsFiles },
  server: {
    port: 5173,
    strictPort: true,
    // The web back end (`uv run ava-web run`) listens on 8080.
    proxy: { '/api': 'http://127.0.0.1:8080' },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['tests/setup.ts'],
    // Only the vitests: e2e/specs/*.spec.ts are Playwright's, run by `npm run e2e`.
    include: ['tests/**/*.test.ts'],
    // Vitest blanks CSS by default; tests read the theme files (theme.test.ts) and style.css's
    // screen-height variants (signInFits.test.ts) as text.
    css: { include: [/theme-\w+\.css/, /\/style\.css/] },
  },
})
