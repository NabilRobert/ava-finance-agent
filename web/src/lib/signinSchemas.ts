// The email sign-in forms' checks in the browser (D93), with zod: an address, an emailed
// code, a password typed to sign in and a new password. A form that fails its check sends
// nothing, and the refused field says why in the page's language (`problemWords`).
//
// The server stays the authority: its Pydantic models and `email-validator` check everything
// again. So these rules are never stricter than the server's, only quicker: an address the
// server would take must pass here (tests/signinSchemas.test.ts keeps the server's own
// accepted cases), and the server refuses whatever slips past. Each limit below names the
// server constant it mirrors; change both together.
import { z } from 'zod'

export const MAX_EMAIL_TYPED = 320 // src/ava/api/email.py: MAX_EMAIL_TYPED
export const MIN_PASSWORD_LENGTH = 10 // src/ava/signin/passwords.py: MIN_PASSWORD_LENGTH
export const MAX_PASSWORD_LENGTH = 200 // src/ava/signin/passwords.py: MAX_PASSWORD_LENGTH
export const EMAIL_CODE_DIGITS = 6 // src/ava/signin/email_codes.py: EMAIL_CODE_DIGITS

const CHECK_PROBLEMS = [
  'emailEmpty',
  'emailShape',
  'emailTooLong',
  'codeShape',
  'passwordEmpty',
  'passwordTooShort',
  'passwordTooLong',
] as const

/** Why a field was refused; each has its words in i18n (`CHECK_WORDS`). */
export type CheckProblem = (typeof CHECK_PROBLEMS)[number]

// Where each problem's words live. Two reuse words the forms already had.
const CHECK_WORDS: Record<CheckProblem, string> = {
  emailEmpty: 'email.check.emailEmpty',
  emailShape: 'email.start.badEmail',
  emailTooLong: 'email.check.emailTooLong',
  codeShape: 'email.check.codeShape',
  passwordEmpty: 'email.check.passwordEmpty',
  passwordTooShort: 'email.password.tooShort',
  passwordTooLong: 'email.check.passwordTooLong',
}

// The shape only: something, one @, something, with no spaces or quotes. zod's default
// pattern refuses addresses email-validator accepts (`rína@例え.jp`, `rina@example.c`), and
// its Unicode one caps the part before the @ at 64 characters, which the server doesn't
// (bug 84); the 320 cap does the length check. Everything else is the server's to refuse,
// as before. No DNS, as on the server.
const ADDRESS_SHAPE = /^[^\s@"]+@[^\s@]+$/u

// Trimmed like the server's `checked_email`.
export const emailSchema = z
  .string()
  .trim()
  .min(1, { error: 'emailEmpty' })
  .max(MAX_EMAIL_TYPED, { error: 'emailTooLong' })
  .pipe(z.email({ pattern: ADDRESS_SHAPE, error: 'emailShape' }))

function withoutSpaces(typed: string): string {
  return typed.replace(/\s/g, '')
}

/** Exactly `digits` digits once spaces are taken out; the server's pattern is `^[0-9]{6}$`. */
export function codeSchema(digits: number = EMAIL_CODE_DIGITS) {
  const pattern = new RegExp(`^[0-9]{${digits}}$`)
  return z
    .string()
    .transform(withoutSpaces)
    .pipe(z.string().regex(pattern, { error: 'codeShape' }))
}

// Signing in takes any password up to the server's cap: one set under an older, shorter
// minimum must still work. Passwords are never trimmed, as on the server.
const typedPasswordSchema = z
  .string()
  .min(1, { error: 'passwordEmpty' })
  .max(MAX_PASSWORD_LENGTH, { error: 'passwordTooLong' })

/** A password being set: the server's minimum (Account passes the one the server sent) and cap. */
export function newPasswordSchema(minLength: number = MIN_PASSWORD_LENGTH) {
  return z.string().min(minLength, { error: 'passwordTooShort' }).max(MAX_PASSWORD_LENGTH, { error: 'passwordTooLong' })
}

// One schema per form. A code's digits come from the server's answer to the send.
export const codeRequestForm = z.object({ email: emailSchema }) // sign-in, forgot password, add email
export const passwordSignInForm = z.object({ email: emailSchema, password: typedPasswordSchema })

export function codeForm(digits: number) {
  return z.object({ code: codeSchema(digits) }) // signing in or adding an email with a code
}

export function newPasswordForm(minLength?: number) {
  return z.object({ password: newPasswordSchema(minLength) }) // Account's form, and a reset's
}

/** Each refused field's problem, by the form's own field names. */
export type FieldProblems<Values> = Partial<Record<keyof Values, CheckProblem>>

/** A form after its check: the cleaned values to send (typed from the schema), or why each
 * refused field was refused. */
export type FormCheck<Values> = { isValid: true; values: Values } | { isValid: false; problems: FieldProblems<Values> }

function isCheckProblem(message: string): message is CheckProblem {
  return (CHECK_PROBLEMS as readonly string[]).includes(message)
}

export function checkForm<Schema extends z.ZodObject>(
  schema: Schema,
  input: z.input<Schema>,
): FormCheck<z.output<Schema>> {
  const checked = schema.safeParse(input)
  if (checked.success) return { isValid: true, values: checked.data }
  const problems: FieldProblems<z.output<Schema>> = {}
  for (const issue of checked.error.issues) {
    const field = issue.path[0]
    // Every refusal here carries one of our own problems: a text box can't give a non-string.
    if (typeof field !== 'string' || !isCheckProblem(issue.message)) continue
    // A top-level path is one of the schema's own keys; zod types paths as plain keys.
    const key = field as keyof z.output<Schema>
    problems[key] = issue.message // a field fails one rule at a time: its checks exclude each other
  }
  return { isValid: false, problems }
}

/** vue-i18n's `t`, as these words use it: a key and its named numbers. */
export type Translate = (key: string, named: Record<string, number>) => string

/** The numbers a form's words may name. Left out, each is the server's own default. */
export type FormLimits = { minLength?: number; digits?: number }

/** The words for a refused field, '' when there is none. */
export function problemWords(translate: Translate, problem: CheckProblem | undefined, limits: FormLimits = {}): string {
  if (problem === undefined) return ''
  return translate(CHECK_WORDS[problem], {
    min: limits.minLength ?? MIN_PASSWORD_LENGTH,
    max: MAX_PASSWORD_LENGTH,
    digits: limits.digits ?? EMAIL_CODE_DIGITS,
  })
}
