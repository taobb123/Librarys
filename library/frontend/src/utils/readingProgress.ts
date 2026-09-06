const STORAGE_KEY = 'library-reading-progress'

export type ReadingFormat = 'pdf' | 'epub' | 'text'

export interface ReadingPosition {
  format: ReadingFormat
  page?: number
  pageCount?: number
  cfi?: string
  scrollTop?: number
  scrollRatio?: number
  percent?: number
  updatedAt: number
}

type ProgressMap = Record<string, ReadingPosition>

function readMap(): ProgressMap {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' ? parsed : {}
  } catch (error) {
    console.error('读取阅读进度失败:', error)
    return {}
  }
}

function writeMap(map: ProgressMap) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(map))
  } catch (error) {
    console.error('保存阅读进度失败:', error)
  }
}

export function getReadingPosition(bookId: number): ReadingPosition | null {
  const saved = readMap()[String(bookId)]
  return saved ?? null
}

export function saveReadingPosition(
  bookId: number,
  position: Omit<ReadingPosition, 'updatedAt'>
) {
  const map = readMap()
  map[String(bookId)] = {
    ...position,
    updatedAt: Date.now(),
  }
  writeMap(map)
}

export function removeReadingPosition(bookId: number) {
  const map = readMap()
  if (!(String(bookId) in map)) return
  delete map[String(bookId)]
  writeMap(map)
}
