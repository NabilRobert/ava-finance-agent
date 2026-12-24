// What a holding can be (AS2, D52): its side, its kind from Yosan's fixed list, and each
// kind's look, the same on the Assets page, its forms and the drawer (boards Aset, AsetAdd).
// The lists mirror src/ava/metadata/vocabulary.py (HoldingSide, HoldingKind) and
// src/ava/holdings/asset_units.py (PRICED_KINDS); the names are messages (assets.kinds.*).
import type { Component } from 'vue'
import {
  ArrowDownLeft,
  ArrowUpRight,
  Banknote,
  Coins,
  Gem,
  House,
  Landmark,
  Motorbike,
  ScrollText,
  Smartphone,
  Tag,
} from 'lucide-vue-next'
import { familyLook } from './categories'

export const HOLDING_SIDES = ['owned', 'owed'] as const
export type HoldingSide = (typeof HOLDING_SIDES)[number]

// In the order the Add form offers them (board AsetAdd).
export const HOLDING_KINDS = [
  'cash',
  'savings',
  'bonds',
  'e_wallet',
  'foreign_currency',
  'gold',
  'silver',
  'property',
  'vehicle',
  'owed_to_me',
  'loan',
  'other',
] as const
export type HoldingKind = (typeof HOLDING_KINDS)[number]

// Counted in a unit and valued at the day's price, so a yearly rate is refused on them.
export const PRICED_KINDS: readonly HoldingKind[] = ['foreign_currency', 'gold', 'silver']
// Gold and silver are counted in grams of their own metal only (D52).
export const METAL_OF_KIND: Partial<Record<HoldingKind, string>> = { gold: 'XAU', silver: 'XAG' }

export function isPricedKind(kind: string): boolean {
  return (PRICED_KINDS as readonly string[]).includes(kind)
}

export interface KindLook {
  icon: Component
  tint: string
  ink: string
}

// A plain look for the quieter kinds: sunk paper with the brand's ink (silver, vehicles).
const PLAIN = { tint: 'var(--sunk)', ink: 'var(--brand-ink)' }
const LOOKS: Record<HoldingKind, KindLook> = {
  cash: { ...familyLook('teal'), icon: Banknote },
  savings: { ...familyLook('blue'), icon: Landmark },
  bonds: { ...familyLook('gold'), icon: ScrollText },
  e_wallet: { ...familyLook('mint'), icon: Smartphone },
  foreign_currency: { ...familyLook('teal'), icon: Coins },
  gold: { ...familyLook('gold'), icon: Gem },
  silver: { ...PLAIN, icon: Gem },
  property: { ...familyLook('blue'), icon: House },
  vehicle: { ...PLAIN, icon: Motorbike },
  owed_to_me: { ...familyLook('teal'), icon: ArrowDownLeft },
  loan: { ...familyLook('red'), icon: ArrowUpRight },
  other: { ...familyLook('other'), icon: Tag },
}

export function kindLook(kind: string): KindLook {
  return LOOKS[kind as HoldingKind] ?? LOOKS.other
}

// The "by kind" bar's colours, biggest share first, as the board draws them; anything past
// the list takes the last. What is owed is always the danger colour.
export const SHARE_COLOURS = [
  'var(--color-brand)',
  'var(--color-teal)',
  'var(--gold)',
  'var(--chart-brand)',
  'var(--color-blush)',
  'var(--pos)',
  'var(--color-mint)',
  'var(--line)',
  'var(--other)',
]
export const OWED_COLOUR = 'var(--neg)'
