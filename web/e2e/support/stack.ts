// Starts e2e/stack.py for one Playwright worker and waits for its `E2E READY {...}` line,
// which carries the web's and the outbox's addresses. Each worker gets its own stack and
// database, so workers never share a server. Stopping sends SIGTERM, on which the stack
// drops its database (stack.py: serve). `isWebSignUpOn: false` starts it with web sign-up
// off, as live, where the first screen is Sign in with "Chat on WhatsApp" (bug 162).
import { spawn, type ChildProcess } from 'node:child_process'
import { fileURLToPath } from 'node:url'

export interface StackUrls {
  web: string
  outbox: string
}

export interface RunningStack {
  urls: StackUrls
  stop: () => Promise<void>
}

const REPO_ROOT = fileURLToPath(new URL('../../..', import.meta.url))
const READY = 'E2E READY '
const START_TIMEOUT_MS = 90_000 // migrating a fresh database takes ~20s on a laptop
const STOP_TIMEOUT_MS = 15_000

function readyLine(child: ChildProcess, log: string[]): Promise<StackUrls> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`the e2e stack did not start:\n${log.join('')}`)), START_TIMEOUT_MS)
    child.stdout?.on('data', (chunk: Buffer) => {
      const text = chunk.toString()
      log.push(text)
      const line = text.split('\n').find((each) => each.startsWith(READY))
      if (!line) return
      clearTimeout(timer)
      resolve(JSON.parse(line.slice(READY.length)) as StackUrls)
    })
    child.stderr?.on('data', (chunk: Buffer) => log.push(chunk.toString()))
    child.on('exit', (code) => {
      clearTimeout(timer)
      reject(new Error(`the e2e stack stopped (exit ${code}) before it was ready:\n${log.join('')}`))
    })
  })
}

function stopped(child: ChildProcess): Promise<void> {
  if (child.exitCode !== null) return Promise.resolve()
  return new Promise((resolve) => {
    const timer = setTimeout(() => child.kill('SIGKILL'), STOP_TIMEOUT_MS)
    child.on('exit', () => {
      clearTimeout(timer)
      resolve()
    })
    child.kill('SIGTERM')
  })
}

export async function startStack(isWebSignUpOn: boolean): Promise<RunningStack> {
  const child = spawn('uv', ['run', '--frozen', 'python', '-u', 'web/e2e/stack.py'], {
    cwd: REPO_ROOT,
    // the stack reuses tests/support
    env: { ...process.env, PYTHONPATH: REPO_ROOT, E2E_WEB_SIGNUP: isWebSignUpOn ? 'on' : 'off' },
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  const log: string[] = []
  const urls = await readyLine(child, log)
  return { urls, stop: () => stopped(child) }
}
