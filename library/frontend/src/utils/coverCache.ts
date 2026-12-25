import { getBookCoverUrl, getBookFileUrl } from '@/api/books'
import { openPdfDocument } from '@/utils/pdfjs'

const coverBlobs = new Map<number, Blob>()
const missingCovers = new Set<number>()
const pendingCovers = new Map<number, Promise<Blob | null>>()

async function renderPdfCover(bookId: number): Promise<Blob | null> {
  const loadingTask = openPdfDocument(getBookFileUrl(bookId))
  const doc = await loadingTask.promise
  try {
    const page = await doc.getPage(1)
    const viewport = page.getViewport({ scale: 0.35 })
    const canvas = document.createElement('canvas')
    canvas.width = Math.floor(viewport.width)
    canvas.height = Math.floor(viewport.height)
    await page.render({ canvas, viewport }).promise
    return await new Promise((resolve) => {
      canvas.toBlob((blob) => resolve(blob), 'image/jpeg', 0.82)
    })
  } finally {
    await loadingTask.destroy()
  }
}

async function loadCoverBlob(bookId: number, format?: string): Promise<Blob | null> {
  try {
    const response = await fetch(getBookCoverUrl(bookId))
    if (response.ok) {
      const blob = await response.blob()
      if (blob.size > 0) {
        return blob
      }
    } else if (response.status !== 404) {
      return null
    }
  } catch {
    return null
  }

  if ((format || '').toLowerCase() !== 'pdf') {
    missingCovers.add(bookId)
    return null
  }

  try {
    const blob = await renderPdfCover(bookId)
    if (!blob) missingCovers.add(bookId)
    return blob
  } catch (error) {
    console.error('绘制封面失败:', error)
    missingCovers.add(bookId)
    return null
  }
}

export async function resolveCoverBlob(bookId: number, format?: string): Promise<Blob | null> {
  const cached = coverBlobs.get(bookId)
  if (cached) return cached
  if (missingCovers.has(bookId)) return null

  const pending = pendingCovers.get(bookId)
  if (pending) return pending

  const task = loadCoverBlob(bookId, format).then((blob) => {
    pendingCovers.delete(bookId)
    if (blob) coverBlobs.set(bookId, blob)
    return blob
  })
  pendingCovers.set(bookId, task)
  return task
}
