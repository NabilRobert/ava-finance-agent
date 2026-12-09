// The three first steps offered to someone with nothing written yet: on Home before the first
// entry (HomeEmpty) and when the first setup is done (SetupDone). Each has an example in the
// person's own words and the page it leads to; each screen draws them its own way. Called
// inside a computed, so the steps follow a change of language.
import { i18n } from '@/i18n'

export interface FirstStep {
  title: string
  example: string
  action: string
  to: string
}

export function firstSteps(): FirstStep[] {
  const t = i18n.global.t
  return [
    {
      title: t('home.steps.first'),
      example: t('common.quoted', { text: t('common.exampleEntry') }),
      action: t('nav.add'),
      to: '/add',
    },
    {
      title: t('home.steps.income'),
      example: t('common.quoted', { text: t('common.exampleIncome') }),
      action: t('nav.add'),
      to: '/add',
    },
    { title: t('home.steps.ask'), example: t('home.steps.askExample'), action: t('nav.ask'), to: '/ask' },
  ]
}
