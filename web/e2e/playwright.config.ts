// The Playwright journeys through sign-in and sign-up (e2e/specs), against a real stack:
// Ava, the web back end and the built page, started per worker by e2e/stack.py. Locally
// they run on demand with Chromium only (`npm run e2e`), so the Mac never runs browsers on
// a plain check; CI, or E2E_ALL_BROWSERS=1, runs WebKit too, from day one.
import { defineConfig, devices } from '@playwright/test'

const isCi = Boolean(process.env.CI)
const isEveryBrowser = isCi || process.env.E2E_ALL_BROWSERS === '1'
const BROWSERS = [
  { name: 'chromium', device: devices['Desktop Chrome'] },
  { name: 'webkit', device: devices['Desktop Safari'] },
]

export default defineConfig({
  testDir: './specs',
  outputDir: './results',
  // Each worker starts its own stack and database (support/fixtures.ts), so two workers
  // never share a server; one locally keeps the Mac light.
  workers: isCi ? 2 : 1,
  // A failed journey gets one retry in CI so its trace is kept, but a journey that passes
  // only on the retry still fails the job: a flaky journey is a bug to fix, not to hide.
  retries: isCi ? 1 : 0,
  failOnFlakyTests: isCi,
  forbidOnly: isCi,
  timeout: 45_000,
  expect: { timeout: 8_000 },
  reporter: isCi ? [['list'], ['github']] : 'list',
  use: {
    trace: 'retain-on-failure',
    testIdAttribute: 'data-test', // the attribute the vitests use
    // A click or read that waits on something that never comes fails at its own step, rather
    // than using up the whole journey's time and naming none (bug 195).
    actionTimeout: 10_000,
  },
  projects: BROWSERS.filter((browser) => isEveryBrowser || browser.name === 'chromium').map((browser) => ({
    name: browser.name,
    use: { ...browser.device },
  })),
})
