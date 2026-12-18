// Signing out forgets everything the app kept for the last person, so the next person in the
// same tab starts on their own entries, with nothing of the last one's (lib/session.ts).
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { assetsState } from '@/lib/assets'
import { customCategories } from '@/lib/customCategories'
import { customKinds } from '@/lib/customKinds'
import { deletionState } from '@/lib/holdingDeletion'
import { session, signOut } from '@/lib/session'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  postJson: vi.fn(),
}))

const BUSINESS = '11111111-1111-1111-1111-111111111111'

function leaveTheLastPersonsState(): void {
  Object.assign(session, {
    businesses: [{ business_id: BUSINESS, name: 'X', business_status: 'approved', membership_status: 'approved' }],
    businessId: BUSINESS,
    currency: 'JPY',
  })
  customCategories.list = [{ category_id: 'c', name: 'Toko A', direction: 'spending', colour: 'gold', icon: 'coffee' }]
  customKinds.list = [{ kind_id: 'k', name: 'Jam', side: 'owned', colour: 'blue', icon: 'watch' }] as never
  assetsState.choice = { is_on: true } as never
  deletionState.facts = { delete_after: '2026-12-25' } as never
}

describe('signing out', () => {
  beforeEach(() => {
    vi.mocked(api.postJson).mockResolvedValue({})
    leaveTheLastPersonsState()
  })

  it('drops the business the last person switched to, and their currency pick', async () => {
    await signOut()
    expect([session.businessId, session.currency, session.businesses]).toEqual([null, null, []])
  })

  it('forgets the last person’s own categories, asset kinds and assets state', async () => {
    await signOut()
    expect(customCategories.list).toEqual([])
    expect(customKinds.list).toEqual([])
    expect(assetsState.choice).toBeNull()
    expect(deletionState.facts).toBeNull()
  })
})
