import { beforeEach, describe, expect, it } from 'vitest'
import {
  getReadingPosition,
  removeReadingPosition,
  saveReadingPosition,
} from '../readingProgress'

describe('readingProgress', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('saves and restores a PDF page', () => {
    saveReadingPosition(12, { format: 'pdf', page: 17, pageCount: 120, percent: 17 / 120 })

    const saved = getReadingPosition(12)
    expect(saved).toMatchObject({
      format: 'pdf',
      page: 17,
      pageCount: 120,
    })
    expect(saved?.updatedAt).toBeTypeOf('number')
  })

  it('keeps progress of other books when updating one', () => {
    saveReadingPosition(1, { format: 'pdf', page: 3 })
    saveReadingPosition(2, { format: 'text', scrollTop: 800 })
    saveReadingPosition(1, { format: 'pdf', page: 9 })

    expect(getReadingPosition(1)?.page).toBe(9)
    expect(getReadingPosition(2)?.scrollTop).toBe(800)
  })

  it('removes a book position', () => {
    saveReadingPosition(5, { format: 'pdf', page: 2 })
    removeReadingPosition(5)
    expect(getReadingPosition(5)).toBeNull()
  })
})
