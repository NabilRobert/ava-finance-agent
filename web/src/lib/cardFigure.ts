// The month's big number, on the brand card (MonthCard.vue) and in Home's phone header
// (HomeFigure.vue): what's left (income minus spending, "Total"), only what went out, or
// only what came in. Both draw it from here, so a choice reads the same at every width.
import { moneyText } from './money'

export type CardFigure = 'net' | 'spending' | 'income'
export const CARD_FIGURES: CardFigure[] = ['net', 'spending', 'income']

// The number's colour on the brand colour; what's left keeps the card's own light ink.
export const FIGURE_INK: Record<CardFigure, string> = {
  net: '',
  spending: 'text-neg-on-brand',
  income: 'text-mint',
}

export interface MonthMoney {
  spent: number
  earned: number
}

export function figureAmount(figure: CardFigure, { spent, earned }: MonthMoney): number {
  return { net: earned - spent, spending: spent, income: earned }[figure]
}

// The number written out, income with its plus; its loading shape while isLoading.
export function figureText(figure: CardFigure, money: MonthMoney, currency?: string, isLoading = false): string {
  const text = moneyText(figureAmount(figure, money), currency, isLoading)
  return figure === 'income' ? `+${text}` : text
}
