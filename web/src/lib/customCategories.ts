// People's own categories (D60) for whoever the session shows: the person, or the business
// they switched to. Loaded when an approved person arrives and again when the scope
// switches (App.vue), and read by lib/categories.ts, so every picker, chip and chart knows
// them. Yosan capitalises names, keeps them unique ignoring case, and gives the colours and
// icons a new one may take, so nothing here is typed twice.
import { reactive } from 'vue'
import { deleteJson, getJson, patchJson, postJson } from '@/lib/api'
import type { Entry } from '@/lib/types'
import { forgetOnSignOut } from './session'

export interface CustomCategory {
  category_id: string
  name: string
  direction: Entry['direction']
  colour: string
  icon: string
}

export interface NewCategory {
  name: string
  direction: Entry['direction']
  colour: string
  icon: string
}

export type CategoryChanges = Partial<Pick<CustomCategory, 'name' | 'colour' | 'icon'>>

interface CategoryList {
  custom?: CustomCategory[]
  colours?: string[]
  icons?: string[]
  max_custom?: number
}

export const customCategories = reactive({
  list: [] as CustomCategory[],
  colours: [] as string[], // the colour families a category may take
  icons: [] as string[], // the icon names a category may take
  maxCustom: 0, // how many one owner may have
})

function scope(businessId: string | null): { business_id?: string } {
  return businessId ? { business_id: businessId } : {}
}

export async function loadCustomCategories(businessId: string | null): Promise<void> {
  const answer = await getJson<CategoryList>('/api/categories', scope(businessId))
  // Anything missing reads as none: the built-ins keep working whatever comes back.
  Object.assign(customCategories, {
    list: answer.custom ?? [],
    colours: answer.colours ?? [],
    icons: answer.icons ?? [],
    maxCustom: answer.max_custom ?? 0,
  })
}

// After a change that worked, or for App.vue: a load that fails keeps what was there, so the
// built-ins still work. A change is never reported as failed only because this reload failed:
// it was kept, and trying it again would be refused (name_taken, or a 404).
export async function refreshCustomCategories(businessId: string | null): Promise<void> {
  try {
    await loadCustomCategories(businessId)
  } catch {
    // Nothing to show: the next load (a scope switch, a page visit) tries again.
  }
}

// A write, then the list as Yosan now has it, whether the write worked or not: one deleted
// elsewhere (a 404) leaves the list instead of staying there to be tried again.
async function thenRefresh<T>(businessId: string | null, write: Promise<T>): Promise<T> {
  try {
    return await write
  } finally {
    await refreshCustomCategories(businessId)
  }
}

export async function addCustomCategory(businessId: string | null, fields: NewCategory): Promise<CustomCategory> {
  const added = await thenRefresh(
    businessId,
    postJson<{ category: CustomCategory }>('/api/categories', { ...fields, ...scope(businessId) }),
  )
  return added.category
}

export async function changeCustomCategory(
  businessId: string | null,
  categoryId: string,
  changes: CategoryChanges,
): Promise<void> {
  await thenRefresh(businessId, patchJson(`/api/categories/${categoryId}`, { ...changes, ...scope(businessId) }))
}

// Deletes one, moving what was filed under it to `moveTo`; how many entries moved.
export async function deleteCustomCategory(
  businessId: string | null,
  categoryId: string,
  moveTo: string,
): Promise<number> {
  const query = { ...scope(businessId), move_to: moveTo }
  const answer = await thenRefresh(businessId, deleteJson<{ moved: number }>(`/api/categories/${categoryId}`, query))
  return answer.moved
}

export function customNamed(name: string | null): CustomCategory | undefined {
  return customCategories.list.find((category) => category.name === name)
}

export function customNamesFor(direction: Entry['direction']): string[] {
  return customCategories.list.filter((category) => category.direction === direction).map((category) => category.name)
}

// The last person's (or their business's) own categories never show for the next one.
forgetOnSignOut(() => {
  Object.assign(customCategories, { list: [], colours: [], icons: [], maxCustom: 0 })
})
