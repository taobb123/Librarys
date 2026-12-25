<template>
  <div
    class="book-reader"
    :class="{ immersive }"
    @mousemove="onReaderMouseMove"
  >
    <div v-if="!currentBook" class="empty-reader">
      <div class="empty-content">
        <p>请从首页选择一本图书开始阅读</p>
      </div>
    </div>

    <div v-else class="reader-container">
      <header v-show="!immersive" class="reader-toolbar">
        <div class="toolbar-title">
          <h3>{{ currentBook.title }}</h3>
          <p class="toolbar-meta">
            <span v-if="locationLabel">{{ locationLabel }}</span>
            <span v-if="currentChapter">{{ currentChapter }}</span>
            <span v-if="lastReadLabel">上次阅读 {{ lastReadLabel }}</span>
          </p>
        </div>
        <div class="toolbar-actions">
          <button type="button" class="tool-btn" :class="{ active: panelOpen && panelTab === 'toc' }" @click="openPanel('toc')">
            目录
          </button>
          <button type="button" class="tool-btn" :class="{ active: panelOpen && panelTab === 'search' }" @click="openPanel('search')">
            搜索
          </button>
          <button type="button" class="tool-btn" :class="{ active: panelOpen && panelTab === 'bookmarks' }" @click="openPanel('bookmarks')">
            书签
          </button>
          <button type="button" class="tool-btn" :class="{ active: panelOpen && panelTab === 'notes' }" @click="openNoteComposer">
            笔记
          </button>
          <button type="button" class="tool-btn" @click="addCurrentBookmark">添加书签</button>
          <button type="button" class="tool-btn" @click="showMetadata = true">资料</button>
          <button
            type="button"
            class="tool-btn favorite-btn"
            :class="{ favorited: isFavorited }"
            :title="isFavorited ? '取消收藏' : '收藏'"
            @click="handleToggleFavorite"
          >
            {{ isFavorited ? '已收藏' : '收藏' }}
          </button>
          <button type="button" class="tool-btn" title="全屏沉浸（F）" @click="enterImmersive">
            全屏
          </button>
        </div>
      </header>

      <div class="reader-body">
        <section class="reader-stage">
          <div v-if="isReadable && !immersive" class="stage-toolbar">
            <button type="button" class="tool-btn" @click="goPrev">上一页</button>
            <button type="button" class="tool-btn" @click="goNext">下一页</button>
            <button type="button" class="tool-btn" @click="zoomOut">缩小</button>
            <span class="zoom-label">{{ zoomLabel }}</span>
            <button type="button" class="tool-btn" @click="zoomIn">放大</button>
            <button v-if="isPdf" type="button" class="tool-btn" @click="fitWidth">适宽</button>
            <span class="stage-progress">{{ progressText }}</span>
          </div>

          <div class="reader-content">
            <div v-if="error" class="error">
              <p>{{ error }}</p>
              <button type="button" @click="loadBook">重试</button>
            </div>
            <div v-show="!error" class="viewer">
              <PdfReader
                v-if="isPdf && currentBook"
                :key="currentBook.id"
                ref="pdfReaderRef"
                :book-id="currentBook.id"
                :src="bookFileUrl"
                hide-toolbar
                @progress="onPdfProgress"
                @outline="onPdfOutline"
              />

              <div
                v-if="isEpub && !useEpubFallback"
                ref="epubContainer"
                class="epub-viewer"
              ></div>

              <div
                v-else-if="isText || (isEpub && useEpubFallback)"
                ref="textContainer"
                class="text-viewer"
                :class="{ 'html-viewer': isHtmlContent }"
                :style="{ fontSize: `${textFontSize}px` }"
              ></div>

              <div v-else-if="supportedFormats.ebook.includes(fileFormat)" class="ebook-format">
                <div class="format-info">
                  <h4>{{ currentBook.file_format?.toUpperCase() }} 格式电子书</h4>
                  <p class="format-desc">
                    {{ currentBook.file_format?.toUpperCase() }} 格式暂不支持在线阅读，您可以下载后使用电子书阅读器打开。
                  </p>
                  <a :href="bookFileUrl" download class="download-btn primary">下载文件</a>
                </div>
              </div>

              <div v-else-if="!isPdf && !isEpub && !isText" class="unsupported-format">
                <div class="format-info">
                  <h4>{{ currentBook.file_format?.toUpperCase() || '未知' }} 格式</h4>
                  <p class="format-desc">该格式暂不支持在线阅读</p>
                  <a :href="bookFileUrl" :download="currentBook.title" class="download-btn primary">下载文件</a>
                </div>
              </div>
            </div>
            <div v-if="loading" class="loading-overlay">加载中...</div>
            <div v-if="toast" class="reader-toast">{{ toast }}</div>
          </div>
        </section>

        <aside v-if="panelOpen && (!immersive || chromeVisible)" class="reader-panel">
          <div class="panel-tabs">
            <button type="button" :class="{ active: panelTab === 'toc' }" @click="panelTab = 'toc'">目录</button>
            <button type="button" :class="{ active: panelTab === 'search' }" @click="panelTab = 'search'">搜索</button>
            <button type="button" :class="{ active: panelTab === 'bookmarks' }" @click="panelTab = 'bookmarks'">书签</button>
            <button type="button" :class="{ active: panelTab === 'notes' }" @click="panelTab = 'notes'">笔记</button>
            <button type="button" :class="{ active: panelTab === 'excerpts' }" @click="panelTab = 'excerpts'">摘录</button>
            <button type="button" class="panel-close" title="关闭辅助栏" @click="closePanel">×</button>
          </div>

          <div v-if="panelTab === 'toc'" class="panel-body">
            <p v-if="tocItems.length === 0" class="panel-empty">这本书没有可用目录</p>
            <button
              v-for="(item, index) in tocItems"
              :key="`${item.title}-${index}`"
              type="button"
              class="toc-item"
              :class="{ current: item.title === currentChapter }"
              :style="{ paddingLeft: `${12 + item.depth * 14}px` }"
              @click="goToToc(item)"
            >
              <span>{{ item.title }}</span>
              <small v-if="item.page">第 {{ item.page }} 页</small>
            </button>
          </div>

          <div v-else-if="panelTab === 'search'" class="panel-body">
            <form class="search-form" @submit.prevent="runSearch">
              <input
                ref="searchInput"
                v-model="searchQuery"
                type="search"
                placeholder="搜索本书正文"
              />
              <button type="submit" class="tool-btn primary">搜索</button>
            </form>
            <p v-if="searching" class="panel-empty">正在搜索...</p>
            <p v-else-if="searchAttempted && searchHits.length === 0" class="panel-empty">没有找到相关内容</p>
            <button
              v-for="(hit, index) in searchHits"
              :key="`${hit.page}-${index}`"
              type="button"
              class="search-hit"
              @click="goToSearchHit(hit)"
            >
              <strong>{{ hit.chapter || (hit.page ? `第 ${hit.page} 页` : '正文') }}</strong>
              <span>{{ hit.snippet }}</span>
              <span v-if="hit.notes?.length" class="related-note">
                相关笔记：{{ hit.notes?.[0]?.excerpt || hit.notes?.[0]?.content }}
              </span>
            </button>
          </div>

          <div v-else-if="panelTab === 'bookmarks'" class="panel-body">
            <p class="panel-hint">书签只用来定位，点击即可跳回。</p>
            <p v-if="bookmarks.length === 0" class="panel-empty">还没有书签</p>
            <article v-for="bookmark in bookmarks" :key="bookmark.id" class="asset-card">
              <button type="button" class="asset-main" @click="goToBookmark(bookmark)">
                <strong>{{ bookmarkLabel(bookmark) }}</strong>
                <small>{{ formatDate(bookmark.created_at) }}</small>
              </button>
              <button type="button" class="delete-btn" @click="removeBookmark(bookmark.id)">删除</button>
            </article>
          </div>

          <div v-else-if="panelTab === 'notes'" class="panel-body">
            <form class="note-form" @submit.prevent="saveNote">
              <label class="excerpt-label">
                摘录
                <textarea v-model="noteExcerpt" rows="3" placeholder="可选。可先选中正文，再按 Ctrl + N"></textarea>
              </label>
              <label class="understanding-label">
                我的理解
                <textarea
                  ref="noteInput"
                  v-model="noteContent"
                  rows="4"
                  placeholder="写下自己的理解，笔记会作为知识资产保存"
                ></textarea>
              </label>
              <button type="submit" class="tool-btn primary">保存笔记</button>
            </form>
            <p v-if="notes.length === 0" class="panel-empty">还没有笔记</p>
            <article v-for="note in notes" :key="note.id" class="asset-card note-card">
              <button type="button" class="asset-jump" @click="goToNote(note)">
                {{ noteLabel(note) }}
              </button>
              <p v-if="note.excerpt" class="excerpt-text">{{ note.excerpt }}</p>
              <p class="note-text">{{ note.content }}</p>
              <small>{{ formatDate(note.created_at) }}</small>
              <button type="button" class="copy-btn" @click="copyNote(note)">复制</button>
              <button type="button" class="delete-btn" @click="removeNote(note.id)">删除</button>
            </article>
          </div>

          <div v-else class="panel-body">
            <p class="panel-hint">摘录来自笔记中保存的原文。</p>
            <p v-if="excerptNotes.length === 0" class="panel-empty">还没有摘录</p>
            <article v-for="note in excerptNotes" :key="note.id" class="asset-card">
              <button type="button" class="asset-jump" @click="goToNote(note)">
                {{ noteLabel(note) }}
              </button>
              <p class="excerpt-text">{{ note.excerpt }}</p>
              <small>{{ formatDate(note.created_at) }}</small>
              <button type="button" class="copy-btn excerpt-copy" @click="copyExcerpt(note)">复制</button>
            </article>
          </div>
        </aside>
      </div>

      <div
        v-if="immersive"
        class="immersive-chrome"
        :class="{ visible: chromeVisible || panelOpen }"
        @mouseenter="showChrome"
      >
        <div class="immersive-top">
          <strong>{{ currentBook.title }}</strong>
          <div class="immersive-actions">
            <button type="button" class="tool-btn" @click="openPanel('toc')">目录</button>
            <button type="button" class="tool-btn" @click="openPanel('search')">搜索</button>
            <button type="button" class="tool-btn" @click="exitImmersive">退出全屏</button>
          </div>
        </div>
        <div class="immersive-bottom">
          <button type="button" class="tool-btn" @click="goPrev">上一页</button>
          <button type="button" class="tool-btn" @click="goNext">下一页</button>
          <span>{{ progressText }}</span>
        </div>
      </div>
    </div>
    <BookMetadataDialog :book="showMetadata ? currentBook : null" @close="showMetadata = false" />
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useBookStore } from '@/stores/bookStore'
import { addReadingTime, getBookFileUrl, searchBookPassages, type Bookmark, type ReadingNote } from '@/api/books'
import PdfReader, { type PdfSearchHit, type PdfTocItem } from '@/components/PdfReader.vue'
import BookMetadataDialog from '@/components/BookMetadataDialog.vue'
import {
  ensureReadingPosition,
  flushReadingPosition,
  getReadingPosition,
  saveReadingPosition,
} from '@/utils/readingProgress'
// @ts-ignore - epubjs类型定义可能不完整
import Epub from 'epubjs'

const emit = defineEmits<{
  immersiveChange: [value: boolean]
}>()

type PanelTab = 'toc' | 'search' | 'bookmarks' | 'notes' | 'excerpts'

interface TocItem {
  title: string
  depth: number
  page?: number | null
  href?: string
}

interface SearchHit {
  page?: number
  snippet: string
  chapter?: string
  href?: string
  cfi?: string
  scrollRatio?: number
  notes?: Array<{ excerpt?: string | null; content: string }>
}

interface ReaderLocation {
  page?: number
  pageCount?: number
  chapter?: string
  position?: string
  percent?: number
}

const PANEL_KEY = 'library-show-reader-panel'
const PANEL_TAB_KEY = 'library-reader-panel-tab'

const bookStore = useBookStore()
const currentBook = computed(() => bookStore.currentBook)
const bookmarks = computed(() => bookStore.bookmarks)
const notes = computed(() => bookStore.notes)
const excerptNotes = computed(() => notes.value.filter((note) => !!note.excerpt))
const loading = ref(false)
const error = ref('')
const showMetadata = ref(false)
const isFavorited = computed(() => currentBook.value?.favorited_at != null)

const panelOpen = ref(localStorage.getItem(PANEL_KEY) === 'true')
const panelTab = ref<PanelTab>((localStorage.getItem(PANEL_TAB_KEY) as PanelTab) || 'toc')
const pdfReaderRef = ref<InstanceType<typeof PdfReader> | null>(null)
const epubContainer = ref<HTMLElement | null>(null)
const textContainer = ref<HTMLElement | null>(null)
const searchInput = ref<HTMLInputElement | null>(null)
const noteInput = ref<HTMLTextAreaElement | null>(null)
const bookRef = ref<any>(null)
const renditionRef = ref<any>(null)
const textContent = ref('')
const useEpubFallback = ref(false)
const isHtmlContent = ref(false)
const tocItems = ref<TocItem[]>([])
const currentChapter = ref('')
const currentPage = ref<number | undefined>()
const currentPageCount = ref<number | undefined>()
const currentPosition = ref('')
const lastReadAt = ref<number | null>(null)
const searchQuery = ref('')
const searchHits = ref<SearchHit[]>([])
const searching = ref(false)
const searchAttempted = ref(false)
const noteExcerpt = ref('')
const noteContent = ref('')
const selectedText = ref('')
const toast = ref('')
const epubFontSize = ref(100)
const textFontSize = ref(16)
const progressPercent = ref(0)
const progressText = ref('阅读进度')
const immersive = ref(false)
const chromeVisible = ref(false)

let persistReady = false
let textScrollHandler: (() => void) | null = null
let textSaveTimer: ReturnType<typeof setTimeout> | null = null
let epubResizeHandler: (() => void) | null = null
let toastTimer: ReturnType<typeof setTimeout> | null = null
let chromeTimer: ReturnType<typeof setTimeout> | null = null
let readingTickAt = Date.now()
let readingTimer: ReturnType<typeof setInterval> | null = null

const supportedFormats = {
  pdf: ['pdf'],
  epub: ['epub'],
  text: ['txt', 'md', 'markdown', 'html', 'htm'],
  ebook: ['azw3', 'mobi', 'azw', 'azw4'],
}

const fileFormat = computed(() => currentBook.value?.file_format?.toLowerCase() || '')
const isPdf = computed(() => supportedFormats.pdf.includes(fileFormat.value))
const isEpub = computed(() => supportedFormats.epub.includes(fileFormat.value))
const isText = computed(() => supportedFormats.text.includes(fileFormat.value))
const isReadable = computed(() => isPdf.value || isEpub.value || isText.value)
const bookFileUrl = computed(() => (currentBook.value ? getBookFileUrl(currentBook.value.id) : ''))
const zoomLabel = computed(() => {
  if (isEpub.value && !useEpubFallback.value) return `${epubFontSize.value}%`
  if (isText.value || useEpubFallback.value) return `${textFontSize.value}px`
  return '缩放'
})
const locationLabel = computed(() => {
  if (currentPage.value && currentPageCount.value) {
    return `第 ${currentPage.value} / ${currentPageCount.value} 页`
  }
  if (currentPage.value) return `第 ${currentPage.value} 页`
  if (progressPercent.value) return `已读 ${progressPercent.value}%`
  return ''
})
const lastReadLabel = computed(() => {
  if (!lastReadAt.value) return ''
  return new Date(lastReadAt.value).toLocaleString('zh-CN')
})

function persistPanel() {
  localStorage.setItem(PANEL_KEY, String(panelOpen.value))
  localStorage.setItem(PANEL_TAB_KEY, panelTab.value)
}

function openPanel(tab: PanelTab) {
  panelOpen.value = true
  panelTab.value = tab
  persistPanel()
  if (tab === 'search') {
    nextTick(() => searchInput.value?.focus())
  }
}

function closePanel() {
  panelOpen.value = false
  persistPanel()
}

function showToast(message: string) {
  toast.value = message
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => {
    toast.value = ''
  }, 1800)
}

function setReadingProgress(percent: number, text: string) {
  progressPercent.value = Math.min(100, Math.max(0, Math.round(percent)))
  progressText.value = text
}

function resetReadingProgress() {
  progressPercent.value = 0
  progressText.value = '阅读进度'
  currentChapter.value = ''
  currentPage.value = undefined
  currentPageCount.value = undefined
  currentPosition.value = ''
}

function rememberLocation(location: ReaderLocation) {
  if (location.page) currentPage.value = location.page
  if (location.pageCount) currentPageCount.value = location.pageCount
  if (location.chapter != null) currentChapter.value = location.chapter
  if (location.position) currentPosition.value = location.position
  lastReadAt.value = Date.now()
}

function onPdfProgress(payload: { page: number; pageCount: number; percent: number; chapter: string }) {
  const percent = payload.pageCount ? (payload.page / payload.pageCount) * 100 : payload.percent
  rememberLocation({
    page: payload.page,
    pageCount: payload.pageCount,
    chapter: payload.chapter,
    position: String(payload.page),
    percent,
  })
  setReadingProgress(percent, `第 ${payload.page} / ${payload.pageCount} 页 · 已读 ${Math.round(percent)}%`)
}

function onPdfOutline(items: PdfTocItem[]) {
  tocItems.value = items.map((item) => ({
    title: item.title,
    depth: item.depth,
    page: item.page,
  }))
}

function flattenEpubToc(items: any[], depth = 0): TocItem[] {
  const result: TocItem[] = []
  for (const item of items || []) {
    result.push({
      title: String(item.label || '未命名章节').replace(/\u0000/g, '').trim() || '未命名章节',
      depth,
      href: item.href,
    })
    if (item.subitems?.length) {
      result.push(...flattenEpubToc(item.subitems, depth + 1))
    }
  }
  return result
}

function chapterFromHref(href?: string) {
  if (!href) return currentChapter.value
  const clean = href.split('#')[0] || href
  const match = [...tocItems.value].reverse().find((item) => {
    const itemHref = item.href?.split('#')[0]
    return !!itemHref && clean.includes(itemHref)
  })
  return match?.title || currentChapter.value
}

function updateEpubProgress(location: any) {
  const displayed = location?.start?.displayed
  const percentage = location?.start?.percentage
  const chapter = chapterFromHref(location?.start?.href)
  rememberLocation({
    page: displayed?.page,
    pageCount: displayed?.total,
    chapter,
    position: location?.start?.cfi,
    percent: typeof percentage === 'number' ? percentage : undefined,
  })
  if (typeof percentage === 'number' && !Number.isNaN(percentage) && percentage > 0) {
    setReadingProgress(percentage * 100, `已读 ${Math.round(percentage * 100)}%`)
    return
  }
  if (displayed?.page && displayed?.total) {
    setReadingProgress((displayed.page / displayed.total) * 100, `第 ${displayed.page} / ${displayed.total} 页`)
    return
  }
  setReadingProgress(0, '阅读中')
}

function updateTextProgress() {
  const el = textContainer.value
  if (!el) return
  const max = el.scrollHeight - el.clientHeight
  const ratio = max > 0 ? el.scrollTop / max : 0
  rememberLocation({
    chapter: currentBook.value?.title,
    position: String(Math.round(ratio * 1000) / 1000),
    percent: ratio,
  })
  setReadingProgress(ratio * 100, `已读 ${Math.round(ratio * 100)}%`)
}

function resizeEpub() {
  if (!renditionRef.value || !epubContainer.value) return
  const rect = epubContainer.value.getBoundingClientRect()
  if (rect.width > 0 && rect.height > 0) {
    renditionRef.value.resize(rect.width, rect.height)
  }
}

watch(
  currentBook,
  async (newBook, oldBook) => {
    if (oldBook) {
      persistTextProgress(oldBook.id)
      flushReadingPosition(oldBook.id)
    }
    persistReady = false
    unbindTextScroll()
    destroyEpub()
    resetReadingProgress()
    tocItems.value = []
    searchHits.value = []
    searchAttempted.value = false
    noteExcerpt.value = ''
    noteContent.value = ''
    if (!newBook) return

    const saved = getReadingPosition(newBook.id)
    lastReadAt.value = saved?.updatedAt || null
    currentChapter.value = saved?.chapter || ''
    currentPage.value = saved?.page
    currentPageCount.value = saved?.pageCount

    loading.value = true
    error.value = ''
    try {
      const format = newBook.file_format?.toLowerCase()
      if (supportedFormats.epub.includes(format)) {
        useEpubFallback.value = false
        try {
          await nextTick()
          await loadEpub()
        } catch (err: any) {
          console.warn('EPUB.js加载失败，使用HTML转换:', err)
          error.value = ''
          loading.value = true
          useEpubFallback.value = true
          await nextTick()
          await loadText()
        }
      } else if (supportedFormats.pdf.includes(format)) {
        loading.value = false
      } else if (supportedFormats.text.includes(format)) {
        await nextTick()
        await loadText()
      } else {
        loading.value = false
      }
    } catch (err: any) {
      error.value = err.message || '加载失败'
      loading.value = false
    }
    if (!error.value) {
      await applyPendingJump()
    }
  },
  { immediate: true }
)

function persistOnLeave() {
  persistTextProgress()
  if (currentBook.value) flushReadingPosition(currentBook.value.id)
}

function flushReadingTime() {
  const bookId = currentBook.value?.id
  const seconds = Math.round((Date.now() - readingTickAt) / 1000)
  readingTickAt = Date.now()
  if (!bookId || document.hidden || seconds < 1) return
  addReadingTime(bookId, Math.min(seconds, 60)).catch((err) => {
    console.error('保存阅读时长失败:', err)
  })
}

function isTypingTarget(target: EventTarget | null) {
  const el = target as HTMLElement | null
  if (!el) return false
  return el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable
}

function showChrome() {
  if (!immersive.value) return
  chromeVisible.value = true
  if (chromeTimer) clearTimeout(chromeTimer)
  chromeTimer = setTimeout(() => {
    if (!panelOpen.value) chromeVisible.value = false
  }, 2200)
}

function onReaderMouseMove(event: MouseEvent) {
  if (!immersive.value) return
  const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
  const y = event.clientY - rect.top
  if (y < 72 || y > rect.height - 72) showChrome()
}

async function refreshReaderLayout() {
  await nextTick()
  resizeEpub()
  if (isPdf.value) pdfReaderRef.value?.fitToWidth()
  window.dispatchEvent(new Event('resize'))
}

async function enterImmersive() {
  if (!currentBook.value || immersive.value) return
  closePanel()
  immersive.value = true
  emit('immersiveChange', true)
  chromeVisible.value = true
  showChrome()
  try {
    if (!document.fullscreenElement) {
      await document.documentElement.requestFullscreen()
    }
  } catch {
    // 浏览器拒绝全屏时，仍进入页面内沉浸阅读
  }
  await refreshReaderLayout()
  showToast('已进入全屏沉浸，按 Esc 或 F 退出')
}

async function exitImmersive() {
  if (!immersive.value) return
  immersive.value = false
  chromeVisible.value = false
  emit('immersiveChange', false)
  if (chromeTimer) {
    clearTimeout(chromeTimer)
    chromeTimer = null
  }
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
  } catch {
    // ignore
  }
  await refreshReaderLayout()
}

function onFullscreenChange() {
  if (!document.fullscreenElement && immersive.value) {
    immersive.value = false
    chromeVisible.value = false
    emit('immersiveChange', false)
    refreshReaderLayout()
  }
}

function onKeydown(event: KeyboardEvent) {
  if (!currentBook.value) return
  if (event.key === 'Escape' && panelOpen.value) {
    event.preventDefault()
    closePanel()
    return
  }
  if (event.key === 'Escape' && immersive.value) {
    event.preventDefault()
    exitImmersive()
    return
  }
  const key = event.key.toLowerCase()
  if ((event.ctrlKey || event.metaKey) && key === 'f') {
    event.preventDefault()
    openPanel('search')
    return
  }
  if (isTypingTarget(event.target)) return
  if (key === 'f' && !event.ctrlKey && !event.metaKey && !event.altKey) {
    event.preventDefault()
    if (immersive.value) exitImmersive()
    else enterImmersive()
    return
  }
  if ((event.ctrlKey || event.metaKey) && key === 'b') {
    event.preventDefault()
    addCurrentBookmark()
    return
  }
  if ((event.ctrlKey || event.metaKey) && key === 'n') {
    event.preventDefault()
    openNoteComposer()
    return
  }
  if (event.key === 'ArrowRight' || event.key === 'PageDown') {
    event.preventDefault()
    goNext()
  } else if (event.key === 'ArrowLeft' || event.key === 'PageUp') {
    event.preventDefault()
    goPrev()
  }
}

onMounted(() => {
  window.addEventListener('beforeunload', persistOnLeave)
  window.addEventListener('keydown', onKeydown)
  document.addEventListener('fullscreenchange', onFullscreenChange)
  readingTickAt = Date.now()
  readingTimer = setInterval(flushReadingTime, 15000)
  if (localStorage.getItem('library-show-bookmarks') === 'true') {
    openPanel('bookmarks')
    localStorage.removeItem('library-show-bookmarks')
  }
})

onUnmounted(() => {
  window.removeEventListener('beforeunload', persistOnLeave)
  window.removeEventListener('keydown', onKeydown)
  document.removeEventListener('fullscreenchange', onFullscreenChange)
  if (immersive.value) {
    immersive.value = false
    emit('immersiveChange', false)
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {})
  }
  if (readingTimer) clearInterval(readingTimer)
  if (toastTimer) clearTimeout(toastTimer)
  if (chromeTimer) clearTimeout(chromeTimer)
  flushReadingTime()
  persistOnLeave()
  cleanup()
})

function destroyEpub() {
  if (epubResizeHandler) {
    window.removeEventListener('resize', epubResizeHandler)
    epubResizeHandler = null
  }
  if (renditionRef.value) {
    try {
      renditionRef.value.destroy()
    } catch {
      // ignore
    }
    renditionRef.value = null
  }
  bookRef.value = null
}

function cleanup() {
  persistTextProgress()
  persistReady = false
  unbindTextScroll()
  destroyEpub()
}

async function waitForEpubContainer() {
  for (let attempt = 0; attempt < 20; attempt += 1) {
    await nextTick()
    const container = epubContainer.value
    if (container && container.clientWidth > 0 && container.clientHeight > 0) {
      return container
    }
    await new Promise((resolve) => requestAnimationFrame(resolve))
  }
  if (!epubContainer.value) throw new Error('EPUB 容器未就绪')
  return epubContainer.value
}

async function displayEpub(target?: string) {
  let timer: ReturnType<typeof setTimeout> | null = null
  try {
    await Promise.race([
      renditionRef.value.display(target),
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error('EPUB 加载超时')), 45000)
      }),
    ])
  } finally {
    if (timer) clearTimeout(timer)
  }
}

async function loadEpub() {
  if (!currentBook.value) return
  const container = await waitForEpubContainer()

  try {
    destroyEpub()
    const response = await fetch(bookFileUrl.value)
    if (!response.ok) throw new Error('无法读取 EPUB 文件')
    const buffer = await response.arrayBuffer()
    // 文件地址没有 .epub 后缀，必须按压缩包打开，否则会一直等目录文件。
    bookRef.value = Epub(buffer, { replacements: 'blobUrl' })
    await bookRef.value.opened
    renditionRef.value = bookRef.value.renderTo(container, {
      width: container.clientWidth,
      height: container.clientHeight,
      spread: 'none',
      flow: 'scrolled-doc',
    })

    try {
      renditionRef.value.hooks.content.register((contents: any) => {
        const doc = contents.document
        if (!doc?.head) return
        const style = doc.createElement('style')
        style.textContent = `
          html, body { margin: 0 !important; padding: 12px 18px !important; background: #f4efe6 !important; }
          footer, .footer, .page-footer { display: none !important; }
        `
        doc.head.appendChild(style)
      })
    } catch {
      // 部分 EPUB.js 版本可能没有 hooks
    }

    renditionRef.value.on('selected', (_cfiRange: string, contents: any) => {
      selectedText.value = contents?.window?.getSelection()?.toString().trim() || ''
    })

    await ensureReadingPosition(currentBook.value.id)
    const saved = getReadingPosition(currentBook.value.id)
    const target = saved?.format === 'epub' && saved.cfi ? saved.cfi : undefined
    resizeEpub()
    try {
      await displayEpub(target)
    } catch (err) {
      if (!target) throw err
      await displayEpub()
    }
    if (!container.querySelector('iframe')) {
      await displayEpub(target)
    }

    try {
      const navigation = await bookRef.value.loaded.navigation
      tocItems.value = flattenEpubToc(navigation?.toc || [])
    } catch (err) {
      console.error('读取 EPUB 目录失败:', err)
      tocItems.value = []
    }

    renditionRef.value.themes.fontSize(`${epubFontSize.value}%`)
    if (!container.querySelector('iframe')) {
      await displayEpub()
    }
    epubResizeHandler = resizeEpub
    window.addEventListener('resize', epubResizeHandler)

    renditionRef.value.on('relocated', (location: any) => {
      updateEpubProgress(location)
      if (!persistReady || !currentBook.value) return
      const cfi = location?.start?.cfi
      if (!cfi) return
      saveReadingPosition(currentBook.value.id, {
        format: 'epub',
        cfi,
        chapter: currentChapter.value || undefined,
        page: location?.start?.displayed?.page,
        pageCount: location?.start?.displayed?.total,
        percent: location?.start?.percentage,
      })
    })

    try {
      const loc = renditionRef.value.currentLocation?.()
      if (loc) updateEpubProgress(loc)
    } catch {
      setReadingProgress(0, '阅读中')
    }

    persistReady = true
    loading.value = false
  } catch (err: any) {
    destroyEpub()
    loading.value = false
    throw err
  }
}

async function loadText() {
  if (!currentBook.value) return
  await nextTick()
  if (!textContainer.value) throw new Error('文本容器未就绪')

  try {
    const { getBookText } = await import('@/api/books')
    const result = await getBookText(currentBook.value.id)
    if (result.success && result.content) {
      textContent.value = result.content
      if (result.type === 'html' || ['html', 'htm'].includes(currentBook.value.file_format?.toLowerCase() || '')) {
        isHtmlContent.value = true
        textContainer.value.innerHTML = result.content
      } else if (result.format === 'html' && result.original_format === 'epub') {
        isHtmlContent.value = true
        textContainer.value.innerHTML = result.content
      } else {
        isHtmlContent.value = false
        textContainer.value.innerHTML = formatTextContent(result.content)
      }
      tocItems.value = [{ title: currentBook.value.title, depth: 0 }]
      await ensureReadingPosition(currentBook.value.id)
      restoreTextProgress()
      bindTextScroll()
      updateTextProgress()
      persistReady = true
      error.value = ''
      loading.value = false
    } else {
      throw new Error(result.message || '读取文本失败')
    }
  } catch (err: any) {
    error.value = `文本加载失败: ${err.message}`
    loading.value = false
    throw err
  }
}

function unbindTextScroll() {
  if (textContainer.value && textScrollHandler) {
    textContainer.value.removeEventListener('scroll', textScrollHandler)
  }
  textScrollHandler = null
  if (textSaveTimer) {
    clearTimeout(textSaveTimer)
    textSaveTimer = null
  }
}

function persistTextProgress(bookId = currentBook.value?.id) {
  if (!persistReady || !bookId || !textContainer.value) return
  const el = textContainer.value
  const scrollHeight = el.scrollHeight
  const scrollRatio = scrollHeight > 0 ? el.scrollTop / scrollHeight : 0
  saveReadingPosition(bookId, {
    format: 'text',
    scrollTop: el.scrollTop,
    scrollRatio,
    chapter: currentBook.value?.title,
    percent: scrollRatio,
  })
}

function restoreTextProgress() {
  if (!currentBook.value || !textContainer.value) return
  const saved = getReadingPosition(currentBook.value.id)
  if (saved?.format !== 'text') return
  const el = textContainer.value
  if (saved.scrollRatio != null) {
    el.scrollTop = saved.scrollRatio * el.scrollHeight
  } else if (saved.scrollTop != null) {
    el.scrollTop = saved.scrollTop
  }
}

function bindTextScroll() {
  unbindTextScroll()
  if (!textContainer.value) return
  textScrollHandler = () => {
    updateTextProgress()
    if (textSaveTimer) clearTimeout(textSaveTimer)
    textSaveTimer = setTimeout(() => persistTextProgress(), 400)
  }
  textContainer.value.addEventListener('scroll', textScrollHandler)
}

function formatTextContent(content: string): string {
  return content
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/\r\n/g, '<br>')
    .replace(/\n/g, '<br>')
    .replace(/\r/g, '<br>')
}

function formatDate(dateString: string) {
  return new Date(dateString).toLocaleString('zh-CN')
}

function currentReaderLocation(): ReaderLocation {
  if (isPdf.value && pdfReaderRef.value) {
    return pdfReaderRef.value.getLocation()
  }
  if (isEpub.value && renditionRef.value) {
    const loc = renditionRef.value.currentLocation?.()
    return {
      page: loc?.start?.displayed?.page,
      pageCount: loc?.start?.displayed?.total,
      chapter: currentChapter.value,
      position: loc?.start?.cfi || currentPosition.value,
      percent: loc?.start?.percentage,
    }
  }
  return {
    chapter: currentChapter.value || currentBook.value?.title,
    position: currentPosition.value,
    percent: progressPercent.value / 100,
  }
}

function collectSelectedText() {
  if (isPdf.value && pdfReaderRef.value) {
    return pdfReaderRef.value.getSelectedText() || selectedText.value
  }
  return selectedText.value || window.getSelection()?.toString().trim() || ''
}

async function addCurrentBookmark() {
  if (!currentBook.value) return
  const location = currentReaderLocation()
  try {
    await bookStore.addBookmark({
      page_number: location.page,
      position: location.position,
      chapter: location.chapter,
    })
    showToast('已添加书签')
    openPanel('bookmarks')
  } catch (err) {
    console.error('添加书签失败:', err)
    showToast('添加书签失败')
  }
}

function openNoteComposer() {
  const excerpt = collectSelectedText()
  if (excerpt) noteExcerpt.value = excerpt
  openPanel('notes')
  nextTick(() => noteInput.value?.focus())
}

async function saveNote() {
  const content = noteContent.value.trim()
  if (!content) {
    showToast('请先写下自己的理解')
    return
  }
  const location = currentReaderLocation()
  try {
    await bookStore.addNote({
      content,
      excerpt: noteExcerpt.value.trim() || undefined,
      page_number: location.page,
      chapter: location.chapter,
      position: location.position,
    })
    noteContent.value = ''
    noteExcerpt.value = ''
    showToast('笔记已保存')
  } catch (err: any) {
    console.error('保存笔记失败:', err)
    showToast(err?.message || '保存笔记失败')
  }
}

function removeBookmark(bookmarkId: number) {
  if (confirm('确定要删除这个书签吗？')) {
    bookStore.removeBookmark(bookmarkId)
  }
}

function removeNote(noteId: number) {
  if (confirm('确定要删除这条笔记吗？')) {
    bookStore.removeNote(noteId)
  }
}

function noteCopyText(note: ReadingNote) {
  const parts = []
  if (note.excerpt?.trim()) parts.push(note.excerpt.trim())
  if (note.content?.trim()) parts.push(note.content.trim())
  return parts.join('\n\n')
}

async function writeClipboard(text: string, successMessage: string) {
  if (!text) {
    showToast('没有可复制的内容')
    return
  }
  try {
    await navigator.clipboard.writeText(text)
    showToast(successMessage)
  } catch (err) {
    console.error('复制失败:', err)
    showToast('复制失败')
  }
}

function copyNote(note: ReadingNote) {
  writeClipboard(noteCopyText(note), '笔记已复制')
}

function copyExcerpt(note: ReadingNote) {
  writeClipboard((note.excerpt || '').trim(), '摘录已复制')
}

function bookmarkLabel(bookmark: Bookmark) {
  const parts = []
  if (bookmark.page_number) parts.push(`第 ${bookmark.page_number} 页`)
  if (bookmark.chapter) parts.push(bookmark.chapter)
  return parts.join(' · ') || '阅读位置'
}

function noteLabel(note: ReadingNote) {
  const parts = []
  if (note.page_number) parts.push(`第 ${note.page_number} 页`)
  if (note.chapter) parts.push(note.chapter)
  return parts.join(' · ') || '阅读笔记'
}

async function goToBookmark(bookmark: Bookmark) {
  if (isPdf.value && bookmark.page_number) {
    await pdfReaderRef.value?.goToPage(bookmark.page_number)
    return
  }
  if (isEpub.value && renditionRef.value && bookmark.position?.startsWith('epubcfi')) {
    await renditionRef.value.display(bookmark.position)
    return
  }
  if ((isText.value || useEpubFallback.value) && bookmark.position && textContainer.value) {
    const ratio = Number(bookmark.position)
    if (Number.isFinite(ratio)) {
      textContainer.value.scrollTop = ratio * textContainer.value.scrollHeight
    }
  }
}

async function goToNote(note: ReadingNote) {
  await goToBookmark({
    id: note.id,
    book_id: note.book_id,
    page_number: note.page_number || undefined,
    position: note.position || undefined,
    chapter: note.chapter || undefined,
    created_at: note.created_at,
  })
}

async function goToToc(item: TocItem) {
  if (isPdf.value && item.page) {
    await pdfReaderRef.value?.goToPage(item.page)
    return
  }
  if (isEpub.value && renditionRef.value && item.href) {
    await renditionRef.value.display(item.href)
  }
}

async function goToSearchHit(hit: SearchHit) {
  if (isPdf.value && hit.page) {
    await pdfReaderRef.value?.goToPage(hit.page)
    return
  }
  if (isEpub.value && renditionRef.value) {
    if (hit.cfi) {
      await renditionRef.value.display(hit.cfi)
      return
    }
    if (hit.href) {
      await renditionRef.value.display(hit.href)
    }
    return
  }
  if (textContainer.value && hit.scrollRatio != null) {
    textContainer.value.scrollTop = hit.scrollRatio * textContainer.value.scrollHeight
  }
}

async function applyPendingJump() {
  if (!currentBook.value) return
  const raw = localStorage.getItem('library-reader-jump')
  if (!raw) return
  try {
    const jump = JSON.parse(raw)
    if (jump.bookId !== currentBook.value.id) return
    localStorage.removeItem('library-reader-jump')
    if (jump.query) {
      searchQuery.value = jump.query
      openPanel('search')
    }
    for (let attempt = 0; attempt < 25; attempt += 1) {
      if (isPdf.value && jump.page && pdfReaderRef.value?.getLocation().pageCount) {
        await pdfReaderRef.value.goToPage(jump.page)
        return
      }
      if (isEpub.value && renditionRef.value && jump.position) {
        await renditionRef.value.display(jump.position)
        return
      }
      if ((isText.value || useEpubFallback.value) && textContainer.value && jump.position) {
        const ratio = Number(String(jump.position).split(':').pop())
        if (Number.isFinite(ratio)) {
          textContainer.value.scrollTop = ratio * textContainer.value.scrollHeight
        }
        return
      }
      await new Promise((resolve) => setTimeout(resolve, 200))
    }
  } catch (err) {
    console.error('跳转搜索位置失败:', err)
  }
}

async function runSearch() {
  const query = searchQuery.value.trim()
  searchAttempted.value = true
  searchHits.value = []
  if (!query) return
  searching.value = true
  try {
    if (currentBook.value) {
      const passages = await searchBookPassages(currentBook.value.id, query)
      if (passages.length) {
        searchHits.value = passages.map((item) => ({
          page: item.page_number || undefined,
          snippet: item.snippet,
          chapter: item.chapter || undefined,
          href: item.position || undefined,
          cfi: item.position?.startsWith('epubcfi') ? item.position : undefined,
          scrollRatio: item.position?.includes(':')
            ? Number(item.position.split(':').pop())
            : undefined,
          notes: item.notes,
        }))
        return
      }
    }
    if (isPdf.value && pdfReaderRef.value) {
      const hits: PdfSearchHit[] = await pdfReaderRef.value.searchBook(query)
      searchHits.value = hits
      return
    }
    if (isEpub.value && bookRef.value && !useEpubFallback.value) {
      searchHits.value = await searchEpub(query)
      return
    }
    searchHits.value = searchPlainText(query)
  } catch (err) {
    console.error('正文搜索失败:', err)
    showToast('搜索失败')
  } finally {
    searching.value = false
  }
}

async function searchEpub(query: string): Promise<SearchHit[]> {
  const needle = query.toLowerCase()
  const hits: SearchHit[] = []
  const spineItems = bookRef.value?.spine?.spineItems || []
  for (const item of spineItems) {
    try {
      await item.load(bookRef.value.load.bind(bookRef.value))
      const text = item.document?.body?.innerText || ''
      const lower = text.toLowerCase()
      let index = lower.indexOf(needle)
      while (index !== -1 && hits.length < 80) {
        const start = Math.max(0, index - 18)
        const end = Math.min(text.length, index + needle.length + 18)
        hits.push({
          snippet: text.slice(start, end).replace(/\s+/g, ' '),
          chapter: chapterFromHref(item.href),
          href: item.href,
        })
        index = lower.indexOf(needle, index + needle.length)
      }
      item.unload()
    } catch (err) {
      console.error('搜索 EPUB 章节失败:', err)
    }
    if (hits.length >= 80) break
  }
  return hits
}

function searchPlainText(query: string): SearchHit[] {
  const source = textContent.value || textContainer.value?.innerText || ''
  const needle = query.toLowerCase()
  const lower = source.toLowerCase()
  const hits: SearchHit[] = []
  let index = lower.indexOf(needle)
  while (index !== -1 && hits.length < 80) {
    const start = Math.max(0, index - 18)
    const end = Math.min(source.length, index + needle.length + 18)
    hits.push({
      snippet: source.slice(start, end).replace(/\s+/g, ' '),
      chapter: currentBook.value?.title,
      scrollRatio: source.length ? index / source.length : 0,
    })
    index = lower.indexOf(needle, index + needle.length)
  }
  return hits
}

function goPrev() {
  if (isPdf.value) {
    pdfReaderRef.value?.prevPage()
    return
  }
  if (isEpub.value && renditionRef.value) {
    renditionRef.value.prev()
    return
  }
  if (textContainer.value) {
    textContainer.value.scrollBy({ top: -textContainer.value.clientHeight * 0.9, behavior: 'smooth' })
  }
}

function goNext() {
  if (isPdf.value) {
    pdfReaderRef.value?.nextPage()
    return
  }
  if (isEpub.value && renditionRef.value) {
    renditionRef.value.next()
    return
  }
  if (textContainer.value) {
    textContainer.value.scrollBy({ top: textContainer.value.clientHeight * 0.9, behavior: 'smooth' })
  }
}

function zoomIn() {
  if (isPdf.value) {
    pdfReaderRef.value?.zoomIn()
    return
  }
  if (isEpub.value && renditionRef.value) {
    epubFontSize.value = Math.min(180, epubFontSize.value + 10)
    renditionRef.value.themes.fontSize(`${epubFontSize.value}%`)
    return
  }
  textFontSize.value = Math.min(28, textFontSize.value + 1)
}

function zoomOut() {
  if (isPdf.value) {
    pdfReaderRef.value?.zoomOut()
    return
  }
  if (isEpub.value && renditionRef.value) {
    epubFontSize.value = Math.max(80, epubFontSize.value - 10)
    renditionRef.value.themes.fontSize(`${epubFontSize.value}%`)
    return
  }
  textFontSize.value = Math.max(12, textFontSize.value - 1)
}

function fitWidth() {
  pdfReaderRef.value?.fitToWidth()
}

async function loadBook() {
  if (!currentBook.value) return
  error.value = ''
  loading.value = true
  try {
    const format = currentBook.value.file_format?.toLowerCase()
    if (supportedFormats.epub.includes(format)) {
      useEpubFallback.value = false
      try {
        await nextTick()
        await loadEpub()
      } catch (err: any) {
        console.warn('EPUB.js加载失败，使用HTML转换:', err)
        error.value = ''
        loading.value = true
        useEpubFallback.value = true
        await nextTick()
        await loadText()
      }
    } else if (supportedFormats.pdf.includes(format)) {
      loading.value = false
    } else if (supportedFormats.text.includes(format)) {
      await nextTick()
      await loadText()
    } else {
      loading.value = false
    }
  } catch (err: any) {
    error.value = err.message || '加载失败'
    loading.value = false
  }
}

async function handleToggleFavorite() {
  if (!currentBook.value) return
  try {
    await bookStore.toggleFavorite()
  } catch (err: any) {
    alert('操作失败：' + (err.message || '未知错误'))
  }
}
</script>

<style scoped>
.book-reader {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: #f4efe6;
  position: relative;
}

.book-reader.immersive {
  background: #1f1c19;
}

.book-reader.immersive .reader-content,
.book-reader.immersive .viewer,
.book-reader.immersive .epub-viewer,
.book-reader.immersive .text-viewer {
  background: #1f1c19;
}

.immersive-chrome {
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: 0;
  transition: opacity 0.2s ease;
  z-index: 20;
}

.immersive-chrome.visible {
  opacity: 1;
}

.immersive-chrome:not(.visible) .immersive-top,
.immersive-chrome:not(.visible) .immersive-bottom {
  pointer-events: none;
}

.immersive-top,
.immersive-bottom {
  pointer-events: auto;
  position: absolute;
  left: 0;
  right: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  background: rgba(28, 25, 22, 0.88);
  color: #f4efe6;
}

.immersive-top {
  top: 0;
}

.immersive-bottom {
  bottom: 0;
}

.immersive-top strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 14px;
}

.immersive-actions,
.immersive-bottom {
  gap: 8px;
}

.immersive-actions {
  display: flex;
  flex-shrink: 0;
}

.immersive-bottom span {
  margin-left: auto;
  font-size: 13px;
  color: #d8cfc3;
}

.book-reader.immersive .reader-panel {
  position: absolute;
  top: 56px;
  right: 0;
  bottom: 52px;
  z-index: 21;
}

.empty-reader {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
}

.empty-content {
  text-align: center;
  color: #999;
}

.reader-container {
  height: 100%;
  display: flex;
  flex-direction: column;
  position: relative;
}

.reader-toolbar {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: center;
  padding: 12px 156px 12px 16px;
  background: #fff;
  border-bottom: 1px solid #e2d6c0;
}

.toolbar-title h3 {
  margin: 0;
  font-size: 18px;
  color: #2f2a24;
}

.toolbar-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin: 6px 0 0;
  font-size: 12px;
  color: #6d6458;
}

.toolbar-actions,
.stage-toolbar,
.panel-tabs,
.search-form {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.tool-btn {
  padding: 7px 12px;
  background: #f4f0e8;
  border: 1px solid #ddd2c0;
  border-radius: 6px;
  cursor: pointer;
  font-size: 13px;
  color: #333;
}

.tool-btn:hover,
.tool-btn.active {
  background: #e7f6ee;
  border-color: #42b983;
}

.tool-btn.primary {
  background: #42b983;
  color: white;
  border-color: #42b983;
}

.tool-btn.favorite-btn.favorited {
  color: #c2185b;
  background: #ffe0e8;
  border-color: #f8bbd0;
}

.reader-body {
  flex: 1;
  display: flex;
  min-height: 0;
  position: relative;
}

.reader-stage {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.stage-toolbar {
  padding: 8px 12px;
  background: #323639;
  color: #fff;
}

.stage-toolbar .tool-btn {
  background: #4a4e51;
  color: #fff;
  border-color: #666;
}

.zoom-label,
.stage-progress {
  font-size: 13px;
}

.stage-progress {
  margin-left: auto;
  color: #9ee6c5;
}

.reader-content {
  flex: 1;
  min-height: 0;
  position: relative;
}

.viewer,
.epub-viewer,
.text-viewer {
  width: 100%;
  height: 100%;
}

.epub-viewer {
  overflow: hidden;
}

.epub-viewer :deep(.epub-container) {
  width: 100% !important;
  height: 100% !important;
  overflow: auto !important;
}

.epub-viewer :deep(.epub-view) {
  width: 100% !important;
}

.epub-viewer :deep(iframe) {
  width: 100% !important;
  border: 0;
  visibility: visible !important;
}

.reader-panel {
  width: 320px;
  flex-shrink: 0;
  background: #fff;
  border-left: 1px solid #e2d6c0;
  display: flex;
  flex-direction: column;
}

.panel-tabs {
  padding: 10px;
  border-bottom: 1px solid #eee4d4;
}

.panel-tabs button {
  border: none;
  background: transparent;
  cursor: pointer;
  padding: 6px 8px;
  border-radius: 4px;
  color: #666;
}

.panel-tabs button.active {
  background: #e7f6ee;
  color: #1f7a52;
}

.panel-close {
  margin-left: auto;
  font-size: 18px;
}

.panel-body {
  flex: 1;
  overflow: auto;
  padding: 12px;
}

.panel-empty,
.panel-hint {
  color: #8a8175;
  font-size: 13px;
}

.toc-item,
.search-hit,
.asset-main {
  width: 100%;
  text-align: left;
  border: none;
  background: transparent;
  cursor: pointer;
}

.toc-item,
.search-hit {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 6px;
}

.toc-item:hover,
.search-hit:hover,
.toc-item.current {
  background: #f4efe6;
}

.search-hit {
  flex-direction: column;
  align-items: flex-start;
}

.related-note {
  color: #2f6f52;
  font-size: 12px;
}

.search-form input,
.note-form textarea {
  width: 100%;
  border: 1px solid #ddd2c0;
  border-radius: 6px;
  padding: 8px;
  font: inherit;
}

.search-form input {
  flex: 1;
}

.note-form {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 16px;
}

.note-form label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
  color: #5c564c;
}

.note-form .excerpt-label {
  color: #9a6b12;
}

.note-form .understanding-label {
  color: #2f6f52;
}

.asset-card {
  position: relative;
  padding: 10px 10px 28px;
  margin-bottom: 10px;
  background: #f7f3eb;
  border-radius: 8px;
}

.asset-jump {
  display: block;
  width: 100%;
  padding: 0;
  border: none;
  background: transparent;
  color: inherit;
  font: inherit;
  font-weight: 700;
  text-align: left;
  cursor: pointer;
}

.asset-main strong,
.excerpt-text,
.note-text {
  display: block;
}

.excerpt-text {
  margin: 8px 0;
  padding: 6px 8px;
  border-left: 3px solid #c4922a;
  border-radius: 0 6px 6px 0;
  background: #fff6df;
  color: #8a5a12;
  font-size: 13px;
  user-select: text;
  cursor: text;
}

.note-text {
  margin: 6px 0;
  padding: 6px 8px;
  border-left: 3px solid #2f6f52;
  border-radius: 0 6px 6px 0;
  background: #eef6f1;
  color: #245c43;
  font-size: 13px;
  user-select: text;
  cursor: text;
}

.asset-main small,
.asset-card small {
  color: #8a8175;
  font-size: 11px;
  user-select: text;
}

.copy-btn,
.delete-btn {
  position: absolute;
  bottom: 8px;
  border: none;
  background: transparent;
  cursor: pointer;
  font-size: 12px;
}

.copy-btn {
  right: 48px;
  color: #2f6f52;
}

.excerpt-copy {
  right: 10px;
}

.delete-btn {
  right: 10px;
  color: #c62828;
}

.loading-overlay,
.reader-toast {
  position: absolute;
  z-index: 8;
}

.loading-overlay {
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(244, 239, 230, 0.92);
  color: #666;
}

.reader-toast {
  left: 50%;
  bottom: 18px;
  transform: translateX(-50%);
  padding: 8px 14px;
  background: rgba(50, 54, 57, 0.92);
  color: #fff;
  border-radius: 6px;
  font-size: 13px;
}

.error,
.ebook-format,
.unsupported-format {
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #666;
  text-align: center;
  padding: 24px;
}

.download-btn {
  padding: 10px 18px;
  background: #42b983;
  color: white;
  text-decoration: none;
  border-radius: 4px;
}

.text-viewer {
  overflow-y: auto;
  padding: 20px;
  background: #fff;
  color: #333;
  line-height: 1.8;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Microsoft YaHei', Arial, sans-serif;
}

.text-viewer.html-viewer {
  padding: 0;
}

.text-viewer.html-viewer :deep(img) {
  max-width: 100%;
  height: auto;
}

@media (max-width: 960px) {
  .reader-toolbar,
  .reader-body {
    flex-direction: column;
  }

  .reader-panel {
    width: 100%;
    max-height: 42%;
    border-left: none;
    border-top: 1px solid #e2d6c0;
  }
}
</style>
