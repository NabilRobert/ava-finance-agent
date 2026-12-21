// The email sign-in forms' checks (lib/signinSchemas.ts, D93): each accepts what the server
// accepts and refuses each bad case with its own problem. The server stays the authority, so
// the browser must never be the stricter one.
import { describe, expect, it } from 'vitest'
import { i18n } from '@/i18n'
import {
  checkForm,
  codeForm,
  codeSchema,
  emailSchema,
  MAX_EMAIL_TYPED,
  MAX_PASSWORD_LENGTH,
  MIN_PASSWORD_LENGTH,
  newPasswordForm,
  newPasswordSchema,
  passwordSignInForm,
  problemWords,
  type Translate,
} from '@/lib/signinSchemas'

// Addresses the server's `checked_email` (email-validator) accepted on 2026-12-21. zod's
// default pattern refused the first two, and its Unicode one the third (bug 84), which is
// why the schema has its own.
const SERVER_ACCEPTS = [
  'rína@例え.jp',
  'rina@example.c',
  `${'x'.repeat(65)}@example.com`,
  `${'x'.repeat(200)}@example.com`,
  'rina@example.com',
  'rina+yosan@gmail.com',
  'R.ina@Gmail.COM',
  'a@b.co',
  "o'brien@example.ie",
  'rina@sub.example.co.id',
]

function problemOf(result: { success: boolean; error?: { issues: { message: string }[] } }): string | undefined {
  return result.error?.issues[0]?.message
}

const translate: Translate = (key, named) => i18n.global.t(key, named)

describe('the email check', () => {
  it.each(SERVER_ACCEPTS)('accepts %s, as the server does', (address) => {
    expect(emailSchema.safeParse(address).success).toBe(true)
  })

  it('trims the address, as the server does', () => {
    expect(emailSchema.parse('  rina@example.com ')).toBe('rina@example.com')
  })

  it.each(['', '   '])('refuses an empty address (%j)', (typed) => {
    expect(problemOf(emailSchema.safeParse(typed))).toBe('emailEmpty')
  })

  it.each(['rina', 'rina@', '@example.com', 'rina@exa mple.com', 'rina@@example.com'])(
    'refuses %s, which has no address shape',
    (typed) => {
      expect(problemOf(emailSchema.safeParse(typed))).toBe('emailShape')
    },
  )

  it("refuses an address over the server's length cap", () => {
    const tooLong = `${'r'.repeat(MAX_EMAIL_TYPED)}@example.com`
    expect(problemOf(emailSchema.safeParse(tooLong))).toBe('emailTooLong')
  })
})

describe('the code check', () => {
  it('accepts six digits, and takes out spaces', () => {
    expect(codeSchema().parse('123456')).toBe('123456')
    expect(codeSchema().parse(' 123 456 ')).toBe('123456')
  })

  it.each(['', '12345', '1234567', '12345a', '١٢٣٤٥٦'])('refuses %j', (typed) => {
    expect(problemOf(codeSchema().safeParse(typed))).toBe('codeShape')
  })

  it("follows the digits the server's answer gave", () => {
    expect(codeSchema(4).safeParse('1234').success).toBe(true)
    expect(codeSchema(4).safeParse('123456').success).toBe(false)
  })
})

describe('the new password check', () => {
  it("refuses one under the server's minimum and accepts one at it", () => {
    expect(problemOf(newPasswordSchema().safeParse('x'.repeat(MIN_PASSWORD_LENGTH - 1)))).toBe('passwordTooShort')
    expect(newPasswordSchema().safeParse('x'.repeat(MIN_PASSWORD_LENGTH)).success).toBe(true)
  })

  it("accepts one at the server's cap and refuses one over it", () => {
    expect(newPasswordSchema().safeParse('x'.repeat(MAX_PASSWORD_LENGTH)).success).toBe(true)
    expect(problemOf(newPasswordSchema().safeParse('x'.repeat(MAX_PASSWORD_LENGTH + 1)))).toBe('passwordTooLong')
  })

  it('follows the minimum Account was given by the server', () => {
    expect(newPasswordSchema(12).safeParse('x'.repeat(11)).success).toBe(false)
  })

  it('keeps spaces, as the server does', () => {
    expect(newPasswordSchema().parse('  kopi susu  ')).toBe('  kopi susu  ')
  })
})

describe('the password sign-in check', () => {
  it('accepts a password shorter than today’s minimum, set under an older one', () => {
    expect(checkForm(passwordSignInForm, { email: 'rina@example.com', password: 'short' }).isValid).toBe(true)
  })

  it('refuses an empty or over-long password', () => {
    const empty = checkForm(passwordSignInForm, { email: 'rina@example.com', password: '' })
    const tooLong = checkForm(passwordSignInForm, {
      email: 'rina@example.com',
      password: 'x'.repeat(MAX_PASSWORD_LENGTH + 1),
    })
    expect(empty).toEqual({ isValid: false, problems: { password: 'passwordEmpty' } })
    expect(tooLong).toEqual({ isValid: false, problems: { password: 'passwordTooLong' } })
  })
})

describe('checking a form', () => {
  it('gives the cleaned values to send', () => {
    expect(checkForm(codeForm(6), { code: '123 456' })).toEqual({ isValid: true, values: { code: '123456' } })
  })

  it('names each refused field with its problem', () => {
    expect(checkForm(passwordSignInForm, { email: ' ', password: '' })).toEqual({
      isValid: false,
      problems: { email: 'emailEmpty', password: 'passwordEmpty' },
    })
  })

  it("says why in words, with the form's own numbers", () => {
    expect(problemWords(translate, undefined)).toBe('')
    expect(problemWords(translate, 'passwordTooShort', { minLength: 12 })).toBe(
      'A password needs at least 12 characters.',
    )
    expect(problemWords(translate, 'codeShape', { digits: 4 })).toBe('The code is 4 digits. Check it in the email.')
    expect(problemWords(translate, 'passwordTooLong')).toBe('A password can have at most 200 characters.')
  })

  it('refuses a new password through its form', () => {
    expect(checkForm(newPasswordForm(), { password: 'short' })).toEqual({
      isValid: false,
      problems: { password: 'passwordTooShort' },
    })
  })
})
