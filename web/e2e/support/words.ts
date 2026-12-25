// The page's English words, read from the same i18n files the page uses, so a journey
// checks what a person reads without copying text into the specs. `{name}` places are
// filled from `values`; plural forms (`a | b`) give the first.
import messages from '../../src/i18n/en'

export function say(key: string, values: Record<string, string | number> = {}): string {
  let found: object | string = messages
  for (const part of key.split('.')) {
    const next: object | string | undefined = typeof found === 'object' ? Reflect.get(found, part) : undefined
    if (next === undefined) throw new Error(`no English message ${key}`)
    found = next
  }
  if (typeof found !== 'string') throw new Error(`${key} is a group of messages, not one`)
  const first = found.split(' | ')[0]
  return first.replace(/\{(\w+)\}/g, (_whole, name: string) => String(values[name] ?? `{${name}}`))
}
