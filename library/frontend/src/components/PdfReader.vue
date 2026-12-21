<template>
  <div ref="rootEl" class="pdf-reader">
    <div v-if="loading" class="pdf-status">PDF 加载中...</div>
    <div v-else-if="error" class="pdf-status error">
      <p>{{ error }}</p>
      <button type="button" @click="loadPdf">重试</button>
    </div>
    <template v-else>
      <div v-if="!hideToolbar" class="pdf-toolbar">
        <button type="button" :disabled="currentPage <= 1" @click="goToPage(currentPage - 1)">
          上一页
        </button>
        <label class="page-info">
          <input
            type="number"
            min="1"
            :max="pageCount"
            :value="currentPage"
            @change="onPageInput"
          />
          <span>/ {{ pageCount }}</span>
        </label>
        <button
          type="button"
          :disabled="currentPage >= pageCount"
          @click="goToPage(currentPage + 1)"
        >
          下一页
        </button>
        <button type="button" title="缩小（Ctrl + 滚轮）" @click="adjustZoom(-0.2)">缩小</button>
        <span class="zoom-label">{{ Math.round(scale * 100) }}%</span>
        <button type="button" title="放大（Ctrl + 滚轮）" @click="adjustZoom(0.2)">放大</button>
        <button type="button" title="适合宽度" @click="fitToWidth">适宽</button>
        <span class="progress-label">已读 {{ progressPercent }}%</span>
      </div>
      <div v-if="restoreHint" class="restore-hint">{{ restoreHint }}</div>
      <div ref="scrollEl" class="pdf-scroll" @scroll="onScroll">
        <div
          v-for="pageNum in pageCount"
          :key="pageNum"
          class="pdf-page-slot"
          :data-page="pageNum"
          :style="{ minHeight: `${slotHeight}px` }"
        >
          <div class="pdf-page-frame" :style="{ '--total-scale-factor': String(scale) }">
            <canvas :data-page-canvas="pageNum"></canvas>
            <div class="textLayer" :data-page-text="pageNum"></div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { getDocument, GlobalWorkerOptions, TextLayer } from 'pdfjs-dist'
import type { PDFDocumentProxy } from 'pdfjs-dist'
import pdfWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import { ensureReadingPosition, flushReadingPosition, getReadingPosition, saveReadingPosition } from '@/utils/readingProgress'

GlobalWorkerOptions.workerSrc = pdfWorker

const props = defineProps<{
  bookId: number
  src: string
  hideToolbar?: boolean
}>()

export interface PdfTocItem {
  title: string
  page: number | null
  depth: number
}

export interface PdfSearchHit {
  page: number
  snippet: string
  chapter: string
}

const emit = defineEmits<{
  progress: [payload: { page: number; pageCount: number; percent: number; chapter: string }]
  outline: [items: PdfTocItem[]]
}>()

const loading = ref(true)
const error = ref('')
const pageCount = ref(0)
const currentPage = ref(1)
const restoreHint = ref('')
const progressPercent = computed(() => {
  if (!pageCount.value) return 0
  return Math.min(100, Math.round((currentPage.value / pageCount.value) * 100))
})
const scale = ref(1.2)
const slotHeight = ref(800)
const scrollEl = ref<HTMLElement | null>(null)
const rootEl = ref<HTMLElement | null>(null)

let pdfDoc: PDFDocumentProxy | null = null
let loadingTask: ReturnType<typeof getDocument> | null = null
let readyToSave = false
let loadSeq = 0
let saveTimer: ReturnType<typeof setTimeout> | null = null
let scrollTimer: ReturnType<typeof setTimeout> | null = null
let zoomTimer: ReturnType<typeof setTimeout> | null = null
let hintTimer: ReturnType<typeof setTimeout> | null = null
let observer: IntersectionObserver | null = null
const rendering = new Set<number>()
const rendered = new Set<number>()
const renderTasks = new Map<number, { cancel: () => void; promise: Promise<void> }>()
const outlineItems = ref<PdfTocItem[]>([])
const MIN_SCALE = 0.4
const MAX_SCALE = 5

watch([currentPage, pageCount], ([page, total]) => {
  if (!total) return
  emit('progress', {
    page,
    pageCount: total,
    percent: (page / total) * 100,
    chapter: chapterForPage(page),
  })
})

watch(
  () => [props.bookId, props.src] as const,
  ([, src], [prevBookId]) => {
    if (prevBookId) {
      persistNow(prevBookId)
    }
    if (src) {
      loadPdf()
    }
  }
)

function persistOnLeave() {
  persistNow()
}

function showRestoreHint(page: number) {
  restoreHint.value = `已恢复到上次阅读位置：第 ${page} 页`
  if (hintTimer) clearTimeout(hintTimer)
  hintTimer = setTimeout(() => {
    restoreHint.value = ''
    hintTimer = null
  }, 3500)
}

onMounted(() => {
  loadPdf()
  window.addEventListener('keydown', onKeydown)
  window.addEventListener('beforeunload', persistOnLeave)
  rootEl.value?.addEventListener('wheel', onWheel, { passive: false })
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('beforeunload', persistOnLeave)
  rootEl.value?.removeEventListener('wheel', onWheel)
  persistNow()
  cleanup()
})

function cleanup() {
  readyToSave = false
  if (saveTimer) {
    clearTimeout(saveTimer)
    saveTimer = null
  }
  if (scrollTimer) {
    clearTimeout(scrollTimer)
    scrollTimer = null
  }
  if (zoomTimer) {
    clearTimeout(zoomTimer)
    zoomTimer = null
  }
  if (hintTimer) {
    clearTimeout(hintTimer)
    hintTimer = null
  }
  restoreHint.value = ''
  observer?.disconnect()
  observer = null
  cancelRenders()
  if (pdfDoc) {
    pdfDoc.cleanup()
    pdfDoc = null
  }
  if (loadingTask) {
    loadingTask.destroy()
    loadingTask = null
  }
}

async function loadPdf() {
  const seq = ++loadSeq
  cleanup()
  loading.value = true
  error.value = ''

  if (!props.src) {
    loading.value = false
    error.value = '缺少 PDF 地址'
    return
  }

  try {
    loadingTask = getDocument({
      url: props.src,
      withCredentials: false,
      disableRange: true,
    })
    const doc = await loadingTask.promise
    if (seq !== loadSeq) {
      doc.cleanup()
      return
    }
    pdfDoc = doc
    pageCount.value = pdfDoc.numPages

    loading.value = false
    await nextTick()
    if (seq !== loadSeq) return
    await ensureReadingPosition(props.bookId)
    if (seq !== loadSeq) return
    await applyFitWidthScale()
    if (seq !== loadSeq) return
    const saved = getReadingPosition(props.bookId)
    const targetPage =
      saved?.format === 'pdf' && saved.page
        ? clampPage(saved.page)
        : 1
    await goToPage(targetPage, false)
    if (seq !== loadSeq) return
    bindObserver()
    await loadOutline()
    if (seq === loadSeq) {
      readyToSave = true
      if (saved?.format === 'pdf' && saved.page && targetPage > 1) {
        showRestoreHint(targetPage)
      }
      emit('progress', {
        page: currentPage.value,
        pageCount: pageCount.value,
        percent: pageCount.value ? (currentPage.value / pageCount.value) * 100 : 0,
        chapter: chapterForPage(currentPage.value),
      })
    }
  } catch (err: any) {
    if (seq !== loadSeq) return
    error.value = err?.message || 'PDF 加载失败'
    loading.value = false
  }
}

function bindObserver() {
  if (!scrollEl.value) return
  observer?.disconnect()
  observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        const pageNum = Number((entry.target as HTMLElement).dataset.page)
        if (!pageNum) continue
        if (entry.isIntersecting) {
          renderPage(pageNum)
        } else {
          unrenderPage(pageNum)
        }
      }
    },
    {
      root: scrollEl.value,
      rootMargin: '400px 0px',
      threshold: 0.01,
    }
  )

  scrollEl.value.querySelectorAll<HTMLElement>('.pdf-page-slot').forEach((slot) => {
    observer?.observe(slot)
  })
}

function cancelRenders() {
  renderTasks.forEach((task) => {
    try {
      task.cancel()
    } catch {
      // ignore
    }
  })
  renderTasks.clear()
  rendering.clear()
  rendered.clear()
}

async function applyFitWidthScale() {
  if (!pdfDoc || !scrollEl.value) return
  const firstPage = await pdfDoc.getPage(1)
  const base = firstPage.getViewport({ scale: 1 })
  const available = Math.max(240, scrollEl.value.clientWidth - 32)
  scale.value = clampScale(available / base.width)
  updateSlotSize(firstPage)
}

function updateSlotSize(page: { getViewport: (params: { scale: number }) => { width: number; height: number } }) {
  const viewport = page.getViewport({ scale: scale.value })
  slotHeight.value = Math.ceil(viewport.height + 24)
}

function clampScale(value: number) {
  return Math.min(MAX_SCALE, Math.max(MIN_SCALE, Number(value.toFixed(2))))
}

async function renderPage(pageNum: number, force = false) {
  if (!pdfDoc || (!force && (rendering.has(pageNum) || rendered.has(pageNum)))) return
  const canvas = scrollEl.value?.querySelector<HTMLCanvasElement>(
    `[data-page-canvas="${pageNum}"]`
  )
  if (!canvas) return

  const previous = renderTasks.get(pageNum)
  if (previous) {
    try {
      previous.cancel()
      await previous.promise
    } catch {
      // 取消进行中的绘制后继续
    }
  }
  if (!pdfDoc || !scrollEl.value?.querySelector(`[data-page-canvas="${pageNum}"]`)) return

  rendering.add(pageNum)
  rendered.delete(pageNum)
  try {
    const page = await pdfDoc.getPage(pageNum)
    const dpr = window.devicePixelRatio || 1
    const viewport = page.getViewport({ scale: scale.value })
    canvas.width = Math.floor(viewport.width * dpr)
    canvas.height = Math.floor(viewport.height * dpr)
    canvas.style.width = `${Math.floor(viewport.width)}px`
    canvas.style.height = `${Math.floor(viewport.height)}px`

    const task = page.render({
      canvas,
      viewport,
      ...(dpr === 1 ? {} : { transform: [dpr, 0, 0, dpr, 0, 0] }),
    })
    renderTasks.set(pageNum, task)
    await task.promise
    await renderTextLayer(pageNum, page, viewport)

    if (pageNum === 1) {
      updateSlotSize(page)
    }
    rendered.add(pageNum)
  } catch (err: any) {
    if (err?.name === 'RenderingCancelledException') return
    console.error(`渲染第 ${pageNum} 页失败:`, err)
  } finally {
    renderTasks.delete(pageNum)
    rendering.delete(pageNum)
  }
}

function unrenderPage(pageNum: number) {
  if (!rendered.has(pageNum)) return
  const canvas = scrollEl.value?.querySelector<HTMLCanvasElement>(
    `[data-page-canvas="${pageNum}"]`
  )
  if (canvas) {
    const context = canvas.getContext('2d')
    context?.clearRect(0, 0, canvas.width, canvas.height)
    canvas.width = 0
    canvas.height = 0
  }
  const textLayer = scrollEl.value?.querySelector<HTMLElement>(`[data-page-text="${pageNum}"]`)
  textLayer?.replaceChildren()
  rendered.delete(pageNum)
}

async function renderTextLayer(pageNum: number, page: any, viewport: any) {
  const container = scrollEl.value?.querySelector<HTMLElement>(`[data-page-text="${pageNum}"]`)
  if (!container) return
  container.replaceChildren()
  container.style.width = `${Math.floor(viewport.width)}px`
  container.style.height = `${Math.floor(viewport.height)}px`
  container.style.setProperty('--total-scale-factor', String(scale.value))
  try {
    const textContent = await page.getTextContent()
    const layer = new TextLayer({
      textContentSource: textContent,
      container,
      viewport,
    })
    await layer.render()
  } catch (err) {
    console.error(`渲染第 ${pageNum} 页文字层失败:`, err)
  }
}

async function loadOutline() {
  outlineItems.value = []
  if (!pdfDoc) return
  try {
    const raw = await pdfDoc.getOutline()
    outlineItems.value = await flattenOutline(raw || [], 0)
  } catch (err) {
    console.error('读取 PDF 目录失败:', err)
    outlineItems.value = []
  }
  emit('outline', outlineItems.value)
}

async function flattenOutline(items: any[], depth: number): Promise<PdfTocItem[]> {
  const result: PdfTocItem[] = []
  for (const item of items) {
    result.push({
      title: String(item.title || '未命名章节').replace(/\u0000/g, '').trim() || '未命名章节',
      page: await resolveOutlinePage(item),
      depth,
    })
    if (item.items?.length) {
      result.push(...await flattenOutline(item.items, depth + 1))
    }
  }
  return result
}

async function resolveOutlinePage(item: any): Promise<number | null> {
  if (!pdfDoc) return null
  try {
    let dest = item.dest
    if (typeof dest === 'string') {
      dest = await pdfDoc.getDestination(dest)
    }
    if (!dest && item.unsafeUrl) return null
    const ref = Array.isArray(dest) ? dest[0] : null
    if (!ref) return null
    const index = await pdfDoc.getPageIndex(ref)
    return index + 1
  } catch {
    return null
  }
}

function chapterForPage(page: number) {
  let title = ''
  for (const item of outlineItems.value) {
    if (item.page && item.page <= page) title = item.title
  }
  return title
}

async function searchBook(query: string): Promise<PdfSearchHit[]> {
  const needle = query.trim().toLowerCase()
  if (!pdfDoc || !needle) return []
  const hits: PdfSearchHit[] = []
  for (let pageNum = 1; pageNum <= pdfDoc.numPages; pageNum += 1) {
    const page = await pdfDoc.getPage(pageNum)
    const content = await page.getTextContent()
    const text = content.items.map((item: any) => item.str || '').join('')
    const lower = text.toLowerCase()
    let index = lower.indexOf(needle)
    while (index !== -1 && hits.length < 80) {
      const start = Math.max(0, index - 18)
      const end = Math.min(text.length, index + needle.length + 18)
      hits.push({
        page: pageNum,
        snippet: text.slice(start, end),
        chapter: chapterForPage(pageNum),
      })
      index = lower.indexOf(needle, index + needle.length)
    }
    if (hits.length >= 80) break
  }
  return hits
}

function getSelectedText() {
  return window.getSelection()?.toString().trim() || ''
}

function getLocation() {
  return {
    format: 'pdf' as const,
    page: currentPage.value,
    pageCount: pageCount.value,
    chapter: chapterForPage(currentPage.value),
    percent: pageCount.value ? currentPage.value / pageCount.value : 0,
    position: String(currentPage.value),
  }
}

function clampPage(page: number) {
  return Math.min(pageCount.value, Math.max(1, Math.round(page)))
}

async function goToPage(page: number, persist = true) {
  const target = clampPage(page)
  currentPage.value = target
  await nextTick()
  const slot = scrollEl.value?.querySelector<HTMLElement>(`[data-page="${target}"]`)
  if (slot && scrollEl.value) {
    scrollEl.value.scrollTo({ top: slot.offsetTop, left: 0 })
  }
  await renderPage(target, true)
  if (persist) scheduleSave()
}

function onPageInput(event: Event) {
  const value = Number((event.target as HTMLInputElement).value)
  if (Number.isFinite(value)) {
    goToPage(value)
  }
}

function adjustZoom(delta: number) {
  const next = clampScale(scale.value + delta)
  if (next === scale.value) return
  scale.value = next
  scheduleApplyZoom()
}

async function fitToWidth() {
  await applyFitWidthScale()
  await applyZoom()
}

function scheduleApplyZoom() {
  if (zoomTimer) clearTimeout(zoomTimer)
  zoomTimer = setTimeout(() => {
    applyZoom()
  }, 80)
}

async function applyZoom() {
  if (!pdfDoc) return
  cancelRenders()
  const firstPage = await pdfDoc.getPage(1)
  updateSlotSize(firstPage)
  await nextTick()
  bindObserver()
  await goToPage(currentPage.value, false)
}

function onWheel(event: WheelEvent) {
  if (!event.ctrlKey && !event.metaKey) return
  event.preventDefault()
  const delta = event.deltaY > 0 ? -0.15 : 0.15
  adjustZoom(delta)
}

function onScroll() {
  if (scrollTimer) clearTimeout(scrollTimer)
  scrollTimer = setTimeout(() => {
    updateCurrentPageFromScroll()
  }, 120)
}

function updateCurrentPageFromScroll() {
  if (!scrollEl.value) return
  const containerTop = scrollEl.value.getBoundingClientRect().top
  const slots = scrollEl.value.querySelectorAll<HTMLElement>('.pdf-page-slot')
  let bestPage = currentPage.value
  let bestDist = Infinity

  slots.forEach((slot) => {
    const pageNum = Number(slot.dataset.page)
    const rect = slot.getBoundingClientRect()
    if (rect.bottom <= containerTop + 8) return
    const dist = Math.abs(rect.top - containerTop)
    if (dist < bestDist) {
      bestDist = dist
      bestPage = pageNum
    }
  })

  if (bestPage !== currentPage.value) {
    currentPage.value = bestPage
    scheduleSave()
  }
}

function onKeydown(event: KeyboardEvent) {
  const target = event.target as HTMLElement | null
  if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA')) return
  if (event.ctrlKey || event.metaKey) {
    if (event.key === '=' || event.key === '+') {
      event.preventDefault()
      adjustZoom(0.2)
      return
    }
    if (event.key === '-') {
      event.preventDefault()
      adjustZoom(-0.2)
      return
    }
    if (event.key === '0') {
      event.preventDefault()
      fitToWidth()
      return
    }
  }
}

function scheduleSave() {
  if (!readyToSave) return
  if (saveTimer) clearTimeout(saveTimer)
  saveTimer = setTimeout(() => persistNow(), 400)
}

function persistNow(bookId = props.bookId) {
  if (!readyToSave || !bookId || !pageCount.value) return
  saveReadingPosition(bookId, {
    format: 'pdf',
    page: currentPage.value,
    pageCount: pageCount.value,
    chapter: chapterForPage(currentPage.value) || undefined,
    percent: currentPage.value / pageCount.value,
  })
  flushReadingPosition(bookId)
}

defineExpose({
  goToPage,
  prevPage: () => goToPage(currentPage.value - 1),
  nextPage: () => goToPage(currentPage.value + 1),
  searchBook,
  getOutline: () => outlineItems.value,
  getLocation,
  getSelectedText,
  zoomIn: () => adjustZoom(0.2),
  zoomOut: () => adjustZoom(-0.2),
  fitToWidth,
})
</script>

<style scoped>
.pdf-reader {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: #f6f1e6;
  position: relative;
}

.pdf-status {
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #666;
  gap: 12px;
}

.pdf-status.error {
  color: #ffccbc;
}

.pdf-status button {
  padding: 8px 16px;
  background: #42b983;
  color: white;
  border: none;
  border-radius: 4px;
  cursor: pointer;
}

.pdf-toolbar {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 8px;
  padding: 8px 12px;
  background: #323639;
  color: #fff;
  flex-shrink: 0;
}

.pdf-toolbar button {
  padding: 4px 10px;
  background: #4a4e51;
  color: #fff;
  border: 1px solid #666;
  border-radius: 4px;
  cursor: pointer;
}

.pdf-toolbar button:disabled {
  opacity: 0.45;
  cursor: default;
}

.page-info {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
}

.page-info input {
  width: 64px;
  padding: 4px 6px;
  border: 1px solid #666;
  border-radius: 4px;
  background: #222;
  color: #fff;
  text-align: center;
}

.zoom-label {
  min-width: 48px;
  text-align: center;
  font-size: 13px;
}

.progress-label {
  margin-left: 8px;
  min-width: 72px;
  font-size: 13px;
  color: #9ee6c5;
}

.restore-hint {
  position: absolute;
  top: 12px;
  left: 50%;
  transform: translateX(-50%);
  padding: 8px 14px;
  background: rgba(50, 54, 57, 0.92);
  color: #fff;
  border-radius: 6px;
  font-size: 13px;
  z-index: 20;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.25);
  pointer-events: none;
}

.pdf-scroll {
  flex: 1;
  overflow: auto;
  padding: 0;
}

.pdf-page-slot {
  display: flex;
  justify-content: center;
  margin: 0 auto;
  width: 100%;
  max-width: 100%;
  position: relative;
}

.pdf-page-slot + .pdf-page-slot {
  margin-top: 16px;
}

.pdf-page-frame {
  position: relative;
}

.pdf-page-slot canvas {
  background: #fff;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.35);
}

.pdf-page-frame .textLayer {
  position: absolute;
  left: 0;
  top: 0;
  overflow: hidden;
  line-height: 1;
  text-align: initial;
  transform-origin: 0 0;
  z-index: 2;
}

.pdf-page-frame .textLayer :is(span, br) {
  color: transparent;
  position: absolute;
  white-space: pre;
  cursor: text;
  transform-origin: 0% 0%;
}

.pdf-page-frame .textLayer {
  --min-font-size: 1;
  --text-scale-factor: calc(var(--total-scale-factor) * var(--min-font-size));
  --min-font-size-inv: calc(1 / var(--min-font-size));
}

.pdf-page-frame .textLayer > :not(.markedContent),
.pdf-page-frame .textLayer .markedContent span:not(.markedContent) {
  --font-height: 0;
  font-size: calc(var(--text-scale-factor) * var(--font-height));
  --scale-x: 1;
  --rotate: 0deg;
  transform: rotate(var(--rotate)) scaleX(var(--scale-x)) scale(var(--min-font-size-inv));
}

.pdf-page-frame .textLayer ::selection {
  background: rgba(66, 185, 131, 0.35);
  color: transparent;
}
</style>
