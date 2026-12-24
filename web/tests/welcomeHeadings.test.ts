// Every step before Yosan's pages (the choice, Sign in, Create an account, the code page,
// Connect) has one h1 for screen readers at every size (evidence 103). A phone shows the
// header's h1 and a desktop the column's. Where a desktop drops the headline to fit (short,
// or mid with a compact step), it stays as a visually hidden h1 (sr-only), never display:
// none. jsdom has no media queries, so these read the classes that decide it.
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import WelcomeLayout from '@/components/signin/WelcomeLayout.vue'
import { createAvaRouter } from '@/router'

// The class that hides the column's h1 on a phone, where the header's h1 shows instead.
const PHONE_ONLY_HIDING = 'max-md:hidden'

interface Step {
  name: string
  props: { kicker?: string; head?: string; compact?: boolean }
}

const STEPS: Step[] = [
  { name: 'the choice and Sign in (kicker and head on the card)', props: { kicker: 'Sign in', head: 'Open it.' } },
  { name: 'a compact step (code page, Connect)', props: { kicker: 'Code', head: 'Check your email.', compact: true } },
  { name: 'a step with no head (loading, waiting)', props: {} },
]

function layout(props: Step['props']) {
  return mount(WelcomeLayout, {
    props,
    slots: { default: '<p>step</p>' },
    global: { plugins: [createAvaRouter(createMemoryHistory())] },
  })
}

function hidingClasses(classes: string[]): string[] {
  return classes.filter((name) => name.endsWith(':hidden') || name === 'hidden')
}

describe('one h1 on every welcome step', () => {
  it.each(STEPS)('$name: the phone header has one h1, never hidden', ({ props }) => {
    const headings = layout(props).findAll('header h1')
    expect(headings).toHaveLength(1)
    expect(hidingClasses(headings[0]?.classes() ?? [])).toEqual([])
  })

  it.each(STEPS)('$name: the desktop column has one h1, hidden only on a phone', ({ props }) => {
    const headings = layout(props).findAll('[data-test=welcome-column] h1')
    expect(headings).toHaveLength(1)
    expect(hidingClasses(headings[0]?.classes() ?? [])).toEqual([PHONE_ONLY_HIDING])
  })
})
