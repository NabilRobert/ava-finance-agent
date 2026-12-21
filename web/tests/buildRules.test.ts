// The build keeps fonts as files, so the page's font policy ('self' only) lets them load.
import { describe, expect, it } from 'vitest'
import { keepFontsAsFiles } from '../build-rules'

describe('keepFontsAsFiles', () => {
  it('never inlines a font, however small', () => {
    expect(keepFontsAsFiles('/x/plus-jakarta-sans-latin-ext-400-normal.woff2')).toBe(false)
    expect(keepFontsAsFiles('/x/bangers-vietnamese-400-normal.woff')).toBe(false)
  })

  it('leaves other assets to vite’s usual limit', () => {
    expect(keepFontsAsFiles('/x/logo.svg')).toBeUndefined()
  })
})
