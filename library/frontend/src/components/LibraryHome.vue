<template>
  <div class="dashboard">
    <aside class="dash-nav">
      <div class="brand">图书馆</div>
      <button type="button" class="nav-item" :class="{ active: catalogFilter === 'home' }" @click="showCatalog('home')">首页</button>
      <button type="button" class="nav-item" :class="{ active: catalogFilter === 'all' }" @click="showCatalog('all')">全部图书</button>
      <button type="button" class="nav-item" :class="{ active: catalogFilter === 'favorite' }" @click="showCatalog('favorite')">收藏</button>
    </aside>

    <main class="dash-main">
      <div class="dash-toolbar">
        <div class="search-panel">
          <label class="search-box">
            <span class="search-icon" aria-hidden="true">⌕</span>
            <input
              v-model="query"
              type="search"
              :placeholder="searchPlaceholder"
              @input="scheduleSearch"
            />
          </label>
          <div class="search-scopes">
            <button
              v-for="scope in searchScopeOptions"
              :key="scope"
              type="button"
              class="search-scope-tag"
              :class="{ active: searchScope === scope }"
              @click="selectSearchScope(scope)"
            >
              {{ searchScopeLabels[scope] }}
            </button>
          </div>
        </div>
        <div class="library-actions">
          <button type="button" class="action-btn" :disabled="bookStore.loading" @click="fileInput?.click()">
            导入图书
          </button>
          <input
            ref="fileInput"
            type="file"
            class="file-input"
            accept=".pdf,.epub,.azw,.azw3,.azw4,.mobi,.txt,.md,.markdown,.html,.htm"
            @change="handleImport"
          />
          <button type="button" class="action-btn" :disabled="bookStore.loading" @click="handleScan">
            {{ bookStore.loading ? '处理中...' : '扫描图书' }}
          </button>
          <button type="button" class="action-btn primary" :disabled="bookStore.loading" @click="handleUpdate">
            {{ bookStore.loading ? '处理中...' : '更新数据库' }}
          </button>
        </div>
      </div>
      <p class="search-hint">{{ indexHint }}</p>

      <p v-if="error" class="dash-error">{{ error }}</p>

      <section v-if="query.trim()" class="result-panel">
        <h2>搜索结果</h2>
        <p v-if="searching" class="muted">正在搜索...</p>
        <template v-else>
          <p v-if="!hasResults" class="muted">没有找到匹配的内容。</p>

          <div v-if="results.books.length" class="result-group">
            <h3>图书</h3>
            <button
              v-for="item in results.books"
              :key="`book-${item.id}-${item.match}`"
              type="button"
              class="result-row"
              @click="emit('openBook', item.id, item.match === '笔记')"
            >
              <span class="result-cover">
                <BookCover :book-id="item.id" :title="item.title" :format="item.file_format" />
              </span>
              <span class="result-copy">
                <strong>{{ item.title }}</strong>
                <em>{{ item.author || '作者未知' }} · {{ item.match }}</em>
                <small v-if="item.snippet">{{ item.snippet }}</small>
              </span>
            </button>
          </div>

          <div v-if="results.passages.length" class="result-group">
            <h3>正文</h3>
            <button
              v-for="(item, index) in results.passages"
              :key="`passage-${item.book_id}-${index}`"
              type="button"
              class="result-row passage-row"
              @click="openPassage(item)"
            >
              <span class="result-cover">
                <BookCover :book-id="item.book_id" :title="item.title" :format="item.file_format || undefined" />
              </span>
              <span class="result-copy">
                <strong>{{ item.title }}</strong>
                <em>{{ passageLabel(item) }}</em>
                <small>{{ item.snippet }}</small>
                <small v-if="item.notes.length" class="related-notes">
                  相关笔记：{{ item.notes[0]?.excerpt || item.notes[0]?.content }}
                </small>
              </span>
            </button>
          </div>

          <div v-if="results.notes.length" class="result-group">
            <h3>笔记</h3>
            <button
              v-for="item in results.notes"
              :key="`note-${item.id}`"
              type="button"
              class="result-row"
              @click="emit('openBook', item.book_id, true, { page: item.page_number, position: item.position, chapter: item.chapter })"
            >
              <span class="result-cover">
                <BookCover :book-id="item.book_id" :title="item.title" :format="item.file_format || undefined" />
              </span>
              <span class="result-copy">
                <strong>{{ item.title }}</strong>
                <em>笔记{{ item.page_number ? ` · 第 ${item.page_number} 页` : '' }}</em>
                <small v-if="item.excerpt" class="note-excerpt">{{ item.excerpt }}</small>
                <small class="note-understanding">{{ item.content }}</small>
              </span>
            </button>
          </div>
        </template>
      </section>

      <template v-else>
        <section class="stats">
          <button type="button" class="stat" @click="showCatalog('all')">
            <strong>{{ home?.book_count ?? 0 }}</strong>
            <span>全部图书</span>
          </button>
          <button type="button" class="stat" @click="showCatalog('favorite')">
            <strong>{{ home?.favorite_count ?? 0 }}</strong>
            <span>收藏图书</span>
          </button>
          <div class="stat">
            <strong>{{ home?.reading_count ?? 0 }}</strong>
            <span>正在阅读</span>
          </div>
          <div class="stat">
            <strong>{{ durationLabel }}</strong>
            <span>累计阅读时长</span>
          </div>
        </section>

        <section class="recent">
          <div class="section-head">
            <h2>最近阅读</h2>
            <button
              v-if="home?.continue_reading"
              type="button"
              class="continue-btn"
              @click="emit('openBook', home.continue_reading.id, false)"
            >
              继续阅读
            </button>
          </div>
          <p v-if="loading" class="muted">正在读取阅读记录...</p>
          <p v-else-if="!home?.recent_reading.length" class="muted">打开一本书后，最近阅读会出现在这里。</p>
          <div v-else class="recent-grid">
            <button
              v-for="item in home.recent_reading"
              :key="item.id"
              type="button"
              class="recent-card"
              @click="emit('openBook', item.id, false)"
            >
              <span class="recent-cover">
                <BookCover :book-id="item.id" :title="item.title" :format="item.file_format" />
              </span>
              <strong>{{ item.title }}</strong>
              <em>{{ item.author || item.category || ' ' }}</em>
              <span class="progress-track">
                <span :style="{ width: `${percentOf(item)}%` }"></span>
              </span>
              <small>{{ progressLabel(item) }} · {{ relativeTime(item.updated_at) }}</small>
            </button>
          </div>
        </section>

        <section class="catalog">
          <BookList embedded @select="(bookId) => emit('openBook', bookId, false)" />
        </section>
      </template>
    </main>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import BookCover from '@/components/BookCover.vue'
import BookList from '@/components/BookList.vue'
import {
  getIndexStatus,
  getLibraryHome,
  searchLibrary,
  type IndexStatus,
  type LibraryHome,
  type LibrarySearchResult,
  type SearchScope,
  type PassageHit,
  type ReaderJump,
  type ReadingActivity,
} from '@/api/books'
import { useBookStore } from '@/stores/bookStore'

const emit = defineEmits<{
  openLibrary: []
  openCategory: [category: string]
  openBook: [bookId: number, showBookmarks: boolean, jump?: ReaderJump]
}>()

const bookStore = useBookStore()
const catalogFilter = ref<'home' | 'all' | 'favorite'>('home')
const fileInput = ref<HTMLInputElement | null>(null)

const home = ref<LibraryHome | null>(null)
const loading = ref(false)
const error = ref('')
const query = ref('')
const searchScope = ref<SearchScope>('title')
const searchScopeOptions: SearchScope[] = ['title', 'author', 'category', 'tag', 'note', 'passage']
const searchScopeLabels: Record<SearchScope, string> = {
  title: '书名',
  author: '作者',
  category: '分类',
  tag: '标签',
  note: '笔记',
  passage: '正文',
}
const searchPlaceholder = computed(() => `按${searchScopeLabels[searchScope.value]}搜索`)
const results = ref<LibrarySearchResult>({
  books: [],
  passages: [],
  notes: [],
  index: { total: 0, indexed: 0, pending: 0, failed: 0, chunks: 0, running: false },
})
const indexStatus = ref<IndexStatus | null>(null)
const searching = ref(false)
const hasResults = computed(() => {
  return results.value.books.length + results.value.passages.length + results.value.notes.length > 0
})
const indexHint = computed(() => {
  const label = searchScopeLabels[searchScope.value]
  if (searchScope.value !== 'passage') {
    return `当前按${label}搜索。`
  }
  const status = results.value.index.total ? results.value.index : indexStatus.value
  if (!status || !status.total) return '当前按正文搜索。'
  if (status.pending > 0) {
    return `正在建立正文索引：${status.indexed} / ${status.total}。已完成的书可以按原文搜索。`
  }
  return '当前按正文搜索。'
})
let searchTimer: ReturnType<typeof setTimeout> | null = null
let searchSeq = 0

const durationLabel = computed(() => formatDuration(home.value?.reading_seconds || 0))

function percentOf(item: ReadingActivity) {
  const value = item.percent
  if (value == null || Number.isNaN(value)) return 0
  const percent = value <= 1 ? value * 100 : value
  return Math.min(100, Math.max(0, Math.round(percent)))
}

function progressLabel(item: ReadingActivity) {
  const percent = percentOf(item)
  if (item.page && item.page_count) return `第 ${item.page} / ${item.page_count} 页 · ${percent}%`
  return `阅读 ${percent}%`
}

function relativeTime(value?: string) {
  if (!value) return ''
  const then = new Date(value.replace(' ', 'T')).getTime()
  if (Number.isNaN(then)) return value
  const minutes = Math.max(0, Math.round((Date.now() - then) / 60000))
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours} 小时前`
  return `${Math.round(hours / 24)} 天前`
}

function formatDuration(seconds: number) {
  if (!seconds) return '0 分'
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  if (hours && minutes) return `${hours} 小时 ${minutes} 分`
  if (hours) return `${hours} 小时`
  return `${Math.max(minutes, 1)} 分`
}

async function loadHome() {
  loading.value = true
  error.value = ''
  try {
    home.value = await getLibraryHome()
  } catch (err: any) {
    error.value = err?.response?.data?.message || err?.message || '首页加载失败'
  } finally {
    loading.value = false
  }
}

function selectSearchScope(scope: SearchScope) {
  if (searchScope.value === scope) return
  searchScope.value = scope
  scheduleSearch()
}

function scheduleSearch() {
  if (searchTimer) clearTimeout(searchTimer)
  const text = query.value.trim()
  if (!text) {
    searchSeq += 1
    results.value = {
      books: [],
      passages: [],
      notes: [],
      index: results.value.index,
    }
    searching.value = false
    return
  }
  searching.value = true
  searchTimer = setTimeout(runSearch, 250)
}

function passageLabel(item: PassageHit) {
  const parts = ['正文']
  if (item.page_number) parts.push(`第 ${item.page_number} 页`)
  if (item.chapter) parts.push(item.chapter)
  return parts.join(' · ')
}

function openPassage(item: PassageHit) {
  emit('openBook', item.book_id, false, {
    page: item.page_number,
    position: item.position,
    chapter: item.chapter,
    query: query.value.trim(),
  })
}

async function runSearch() {
  const text = query.value.trim()
  const scope = searchScope.value
  if (!text) return
  const seq = ++searchSeq
  try {
    const data = await searchLibrary(text, scope)
    if (seq !== searchSeq) return
    results.value = data
    indexStatus.value = data.index
  } catch (err: any) {
    if (seq !== searchSeq) return
    error.value = err?.response?.data?.message || err?.message || '搜索失败'
    results.value = {
      books: [],
      passages: [],
      notes: [],
      index: results.value.index,
    }
  } finally {
    if (seq === searchSeq) searching.value = false
  }
}

async function refreshLibrary() {
  await bookStore.fetchCategories()
  await bookStore.fetchBooks(bookStore.selectedCategory || undefined)
  await loadHome()
}

async function handleImport(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  try {
    const result = await bookStore.importBook(file)
    await refreshLibrary()
    alert(result.message || (result.duplicate ? '图书已存在' : '导入完成'))
  } catch (error: any) {
    alert(`导入失败：${error?.message || '未知错误'}`)
  }
}

async function handleScan() {
  if (!confirm('确定要扫描图书目录吗？\n这将添加新发现的图书。')) return
  try {
    const result = await bookStore.scanBooks(false)
    await refreshLibrary()
    const message = result && typeof result === 'object'
      ? `扫描完成！\n新增：${result.added || 0} 本\n跳过重复：${result.skipped_duplicates || 0} 本`
      : '扫描完成！'
    alert(message)
  } catch (error: any) {
    const errorMsg = error?.message || error?.toString() || '未知错误'
    alert(`扫描失败：${errorMsg}\n\n请检查：\n1. 后端服务是否运行\n2. 图书目录路径是否正确\n3. 数据库连接是否正常`)
  }
}

async function handleUpdate() {
  if (!confirm('确定要更新书籍数据库吗？\n这将：\n- 添加新发现的图书\n- 更新已修改的图书信息\n- 删除不存在的图书记录')) return
  try {
    const result = await bookStore.scanBooks(true)
    await refreshLibrary()
    if (result && typeof result === 'object') {
      const added = result.added ?? 0
      const updated = result.updated ?? 0
      const deleted = result.deleted ?? 0
      const skipped = result.skipped_duplicates ?? 0
      alert(`更新完成！\n\n新增：${added} 本\n更新：${updated} 本\n删除：${deleted} 本\n跳过重复：${skipped} 本\n\n总计：${added + updated + deleted} 本图书已处理`)
    } else {
      alert('更新完成，但无法获取详细信息')
    }
  } catch (error: any) {
    const errorMsg = error?.message || error?.toString?.() || '未知错误'
    alert(`更新失败：${errorMsg}`)
  }
}

async function showCatalog(filter: 'home' | 'all' | 'favorite') {
  catalogFilter.value = filter
  query.value = ''
  const category = filter === 'favorite' ? '收藏' : ''
  bookStore.setSelectedCategory(category)
  if (!bookStore.books.length) {
    await bookStore.fetchCategories()
    await bookStore.fetchBooks()
  }
  await nextTick()
  if (filter === 'home') {
    document.querySelector('.dash-main')?.scrollTo({ top: 0, behavior: 'smooth' })
    return
  }
  document.querySelector('.catalog')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

onMounted(async () => {
  await loadHome()
  try {
    indexStatus.value = await getIndexStatus()
  } catch {
    // 索引状态失败不影响首页阅读
  }
})
</script>

<style scoped>
.dashboard {
  height: 100%;
  display: grid;
  grid-template-columns: 188px 1fr;
  background: #f4f1ec;
  color: #2b2723;
}

.dash-nav {
  padding: 22px 14px;
  border-right: 1px solid #e5ddd2;
  background: #faf7f3;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.brand {
  padding: 4px 10px 16px;
  font-size: 18px;
  font-weight: 700;
}

.nav-item {
  border: 0;
  background: transparent;
  text-align: left;
  padding: 9px 10px;
  border-radius: 8px;
  font: inherit;
  color: #5d564e;
  cursor: pointer;
}

.nav-item.active,
.nav-item:hover {
  background: #efe7dc;
  color: #2b2723;
}

.dash-main {
  overflow: auto;
  padding: 22px 148px 48px 28px;
}

.dash-toolbar {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

.search-panel {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 8px;
  flex: 1;
  min-width: 0;
}

.search-scopes {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.search-scope-tag {
  border: 1px solid #e0d6c8;
  background: white;
  border-radius: 999px;
  padding: 4px 10px;
  font: inherit;
  font-size: 12px;
  cursor: pointer;
  color: #5d564e;
}

.search-scope-tag.active {
  background: #2f6f52;
  border-color: #2f6f52;
  color: white;
}

.search-box {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  max-width: 640px;
  padding: 0 14px;
  border: 1px solid #e0d6c8;
  border-radius: 999px;
  background: white;
}

.library-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.file-input {
  display: none;
}

.action-btn {
  border: 1px solid #e0d6c8;
  background: white;
  color: #2b2723;
  border-radius: 999px;
  padding: 8px 14px;
  cursor: pointer;
  font: inherit;
  font-size: 13px;
}

.action-btn:hover:not(:disabled) {
  background: #efe7dc;
}

.action-btn.primary {
  background: #2f6f52;
  border-color: #2f6f52;
  color: white;
}

.action-btn.primary:hover:not(:disabled) {
  background: #275c44;
}

.action-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.search-box input {
  flex: 1;
  border: 0;
  outline: none;
  height: 42px;
  font: inherit;
  background: transparent;
}

.search-icon {
  color: #8a8076;
}

.search-hint,
.muted {
  margin: 8px 0 0;
  color: #8a8076;
  font-size: 13px;
}

.dash-error {
  color: #a33b32;
}

.stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-top: 22px;
}

.stat {
  border: 1px solid #e6ddd2;
  background: white;
  border-radius: 14px;
  padding: 16px 16px 14px;
  text-align: left;
  font: inherit;
  color: inherit;
}

button.stat {
  cursor: pointer;
}

.stat strong {
  display: block;
  font-size: 28px;
  line-height: 1.1;
}

.stat span {
  display: block;
  margin-top: 6px;
  color: #74695d;
  font-size: 13px;
}

.recent,
.result-panel,
.catalog {
  margin-top: 28px;
}

.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.section-head h2,
.result-panel h2,
.result-group h3 {
  margin: 0;
  font-size: 18px;
}

.result-group {
  margin-top: 18px;
}

.result-group h3 {
  font-size: 15px;
  color: #5d564e;
}

.related-notes,
.note-understanding {
  color: #2f6f52 !important;
}

.note-excerpt {
  color: #8a5a12 !important;
}

.continue-btn {
  border: 0;
  background: #2f6f52;
  color: white;
  border-radius: 999px;
  padding: 7px 12px;
  cursor: pointer;
  font: inherit;
  font-size: 13px;
}

.recent-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(132px, 1fr));
  gap: 18px 14px;
  margin-top: 16px;
}

.recent-card,
.result-row {
  border: 0;
  background: transparent;
  padding: 0;
  text-align: left;
  font: inherit;
  color: inherit;
  cursor: pointer;
}

.recent-cover {
  display: block;
  width: 100%;
  aspect-ratio: 2 / 3;
  margin-bottom: 8px;
  box-shadow: 0 8px 18px rgba(70, 52, 32, 0.12);
}

.recent-card strong,
.result-copy strong {
  display: block;
  font-size: 14px;
  line-height: 1.35;
}

.recent-card em,
.recent-card small,
.result-copy em,
.result-copy small {
  display: block;
  margin-top: 4px;
  color: #74695d;
  font-style: normal;
  font-size: 12px;
}

.progress-track {
  display: block;
  height: 4px;
  margin-top: 8px;
  border-radius: 999px;
  background: #e7ddd1;
  overflow: hidden;
}

.progress-track span {
  display: block;
  height: 100%;
  background: #3c9a6e;
}

.result-row {
  display: grid;
  grid-template-columns: 48px 1fr;
  gap: 12px;
  align-items: center;
  width: 100%;
  padding: 10px 0;
  border-bottom: 1px solid #eadfce;
}

.result-cover {
  width: 48px;
  height: 68px;
}

@media (max-width: 860px) {
  .dashboard {
    grid-template-columns: 1fr;
  }

  .dash-nav {
    flex-direction: row;
    align-items: center;
    border-right: 0;
    border-bottom: 1px solid #e5ddd2;
    padding-right: 148px;
  }

  .brand {
    padding: 0 8px 0 0;
  }

  .stats {
    grid-template-columns: 1fr 1fr;
  }

  .dash-toolbar,
  .search-panel {
    flex-direction: column;
    align-items: stretch;
  }

  .library-actions {
    flex-wrap: wrap;
  }
}
</style>
