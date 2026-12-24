// Which way the sign-in page is on: the choice between signing in and creating an account,
// or one of the two (SignIn, SignInChoice, SignInWays). The page used to lead everyone into
// sign-up, so a person with an account made a second one by mistake; now nothing is chosen
// for them. Kept for this tab (sessionStorage), as lib/codeStep.ts keeps the code step, so a
// look at the agreement or "What is Yosan?" and back finds the same way.

export type SignInWay = 'choose' | 'sign-in' | 'sign-up'

const STORAGE_KEY = 'yosan-sign-in-way'
const DEFAULT_WAY: SignInWay = 'choose'
const WAYS: readonly SignInWay[] = ['choose', 'sign-in', 'sign-up']

function isSignInWay(value: string): value is SignInWay {
  return WAYS.some((way) => way === value)
}

// The way kept in this tab, or the choice when none is kept, the storage is blocked, or
// what is kept under the key isn't a way (someone else's value, or an older page's).
export function keptSignInWay(): SignInWay {
  try {
    const kept = window.sessionStorage.getItem(STORAGE_KEY)
    return kept !== null && isSignInWay(kept) ? kept : DEFAULT_WAY
  } catch {
    return DEFAULT_WAY
  }
}

export function keepSignInWay(way: SignInWay): void {
  try {
    window.sessionStorage.setItem(STORAGE_KEY, way)
  } catch {
    // A private window or blocked storage: the way lasts until the page is left.
  }
}
