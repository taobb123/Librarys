import {
  API_BASE_URL,
  deleteReadingProgress,
  getReadingProgress,
  saveReadingProgress,
  type ReadingProgressRecord,
} from '@/api/books'

const STORAGE_KEY = 'library-reading-progress'
const syncEnabled = !import.meta.env.VITEST

export type ReadingFormat = 'pdf' | 'epub' | 'text'

export interface ReadingPosition {
  format: ReadingFormat
  page?: number
  pageCount?: number
  cfi?: string
  chapter?: string
  scrollTop?: number
  scrollRatio?: number
  percent?: number
  updatedAt: number
}

type ProgressMap = Record<string, ReadingPosition>

const syncTimers = new Map<number, ReturnType<typeof setTimeout>>()
const hydrating = new Map<number, Promise<ReadingPosition | null>>()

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

function toRecord(position: ReadingPosition): ReadingProgressRecord {
  return {
    format: position.format,
    page: position.page ?? null,
    page_count: position.pageCount ?? null,
    cfi: position.cfi ?? null,
    chapter: position.chapter ?? null,
    scroll_top: position.scrollTop ?? null,
    scroll_ratio: position.scrollRatio ?? null,
    percent: position.percent ?? null,
  }
}

function fromRecord(record: ReadingProgressRecord): ReadingPosition {
  return {
    format: record.format as ReadingFormat,
    page: record.page ?? undefined,
    pageCount: record.page_count ?? undefined,
    cfi: record.cfi ?? undefined,
    chapter: record.chapter ?? undefined,
    scrollTop: record.scroll_top ?? undefined,
    scrollRatio: record.scroll_ratio ?? undefined,
    percent: record.percent ?? undefined,
    updatedAt: record.updated_at_ms || Date.now(),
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
  if (syncEnabled) {
    scheduleSync(bookId)
  }
}

export function removeReadingPosition(bookId: number) {
  const map = readMap()
  if (String(bookId) in map) {
    delete map[String(bookId)]
    writeMap(map)
  }
  const timer = syncTimers.get(bookId)
  if (timer) {
    clearTimeout(timer)
    syncTimers.delete(bookId)
  }
  if (!syncEnabled) return
  deleteReadingProgress(bookId).catch((error) => {
    console.error('删除服务器阅读进度失败:', error)
  })
}

function scheduleSync(bookId: number) {
  const existing = syncTimers.get(bookId)
  if (existing) clearTimeout(existing)
  syncTimers.set(
    bookId,
    setTimeout(() => {
      syncTimers.delete(bookId)
      void pushReadingPosition(bookId)
    }, 600)
  )
}

export function flushReadingPosition(bookId: number) {
  const existing = syncTimers.get(bookId)
  if (existing) clearTimeout(existing)
  syncTimers.delete(bookId)
  if (!syncEnabled) return
  void pushReadingPosition(bookId, true)
}

async function pushReadingPosition(bookId: number, keepalive = false) {
  const saved = getReadingPosition(bookId)
  if (!saved) return
  const payload = toRecord(saved)
  try {
    if (keepalive) {
      await fetch(`${API_BASE_URL}/api/books/${bookId}/progress`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
        keepalive: true,
      })
      return
    }
    await saveReadingProgress(bookId, payload)
  } catch (error) {
    console.error('同步阅读进度失败:', error)
  }
}

export function ensureReadingPosition(bookId: number): Promise<ReadingPosition | null> {
  if (!syncEnabled) return Promise.resolve(getReadingPosition(bookId))
  const current = hydrating.get(bookId)
  if (current) return current
  const task = hydrateReadingPosition(bookId).finally(() => {
    hydrating.delete(bookId)
  })
  hydrating.set(bookId, task)
  return task
}

async function hydrateReadingPosition(bookId: number): Promise<ReadingPosition | null> {
  const local = getReadingPosition(bookId)
  try {
    const remote = await getReadingProgress(bookId)
    if (!remote) {
      if (local) void pushReadingPosition(bookId)
      return local
    }
    const remotePosition = fromRecord(remote)
    if (!local || remotePosition.updatedAt >= local.updatedAt) {
      const map = readMap()
      map[String(bookId)] = remotePosition
      writeMap(map)
      return remotePosition
    }
    void pushReadingPosition(bookId)
    return local
  } catch (error) {
    console.error('读取服务器阅读进度失败:', error)
    return local
  }
}
