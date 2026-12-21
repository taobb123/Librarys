<template>
  <div class="book-list" :class="{ embedded }">
    <div v-if="!embedded" class="book-list-header">
      <h2>图书目录</h2>
      <div class="header-actions">
        <button @click="fileInput?.click()" class="import-btn" :disabled="loading">
          导入图书
        </button>
        <input
          ref="fileInput"
          type="file"
          class="file-input"
          accept=".pdf,.epub,.azw,.azw3,.azw4,.mobi,.txt,.md,.markdown,.html,.htm"
          @change="handleImport"
        />
        <button @click="handleScan" class="scan-btn" :disabled="loading">
          {{ loading ? '扫描中...' : '扫描图书' }}
        </button>
        <button @click="handleUpdate" class="update-btn" :disabled="loading">
          {{ loading ? '更新中...' : '更新数据库' }}
        </button>
      </div>
    </div>
    <div v-else class="section-head">
      <h2>书库</h2>
      <span class="catalog-count">{{ displayBooks.length }} 本</span>
    </div>

    <label class="catalog-search">
      <span class="catalog-search-label">书名</span>
      <input
        v-model="titleQuery"
        type="search"
        placeholder="按书名搜索"
      />
    </label>

    <div class="categories">
      <button
        v-for="category in categoryList"
        :key="category"
        @click="selectCategory(category)"
        :class="['category-btn', { active: selectedCategory === category }]"
      >
        {{ category }}
        <span class="count">({{ (categories && categories[category]) || 0 }})</span>
      </button>
      <button
        @click="selectCategory('')"
        :class="['category-btn', { active: selectedCategory === '' }]"
      >
        全部
      </button>
    </div>

    <div v-if="availableTags.length" class="tag-filters">
      <button
        @click="selectedTag = ''"
        :class="['tag-filter', { active: selectedTag === '' }]"
      >
        全部标签
      </button>
      <button
        v-for="tag in availableTags"
        :key="tag.name"
        @click="selectedTag = tag.name"
        :class="['tag-filter', { active: selectedTag === tag.name }]"
      >
        {{ tag.name }}
        <span class="count">{{ tag.count }}</span>
      </button>
    </div>

    <div ref="booksContainer" class="books-container">
      <div v-if="loading && (!books || books.length === 0)" class="loading">加载中...</div>
      <div v-else-if="!displayBooks || displayBooks.length === 0" class="empty">
        {{ emptyHint }}
      </div>
      <div v-else class="books">
        <div
          v-for="book in displayBooks"
          :key="book.id"
          :data-book-id="book.id"
          @click="selectBook(book)"
          @contextmenu.prevent="handleRightClick($event, book)"
          :class="['book-item', { active: currentBook?.id === book.id }]"
        >
          <span class="book-cover-slot">
            <BookCover
              v-if="visibleCovers.has(book.id)"
              :book-id="book.id"
              :title="book.title || '未知标题'"
              :format="book.file_format"
            />
            <span v-else class="cover-placeholder">{{ (book.file_format || '书').toUpperCase() }}</span>
          </span>
          <span class="book-copy">
            <span class="book-title">{{ book.title || '未知标题' }}</span>
            <span class="book-meta">
              <span v-if="book.favorited_at" class="favorite-mark">收藏</span>
              <span v-if="book.author" class="author">{{ book.author }}</span>
              <span v-if="book.category" class="category">{{ book.category }}</span>
              <span v-for="tag in (book.tags || []).slice(0, 3)" :key="tag" class="tag">{{ tag }}</span>
              <span class="format">{{ book.file_format?.toUpperCase() || '' }}</span>
            </span>
          </span>
        </div>
      </div>
      
      <!-- 右键菜单 -->
      <div
        v-if="contextMenu.show"
        class="context-menu"
        :style="{ left: contextMenu.x + 'px', top: contextMenu.y + 'px' }"
        @click.stop
      >
        <div class="context-menu-item" @click="openMetadataEditor">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M12 20h9"/>
            <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>
          </svg>
          <span>编辑资料</span>
        </div>
        <div class="context-menu-item" @click="openFileLocation">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>
            <polyline points="9 22 9 12 15 12 15 22"/>
          </svg>
          <span>打开文件位置</span>
        </div>
        <div class="context-menu-item delete-item" @click="showDeleteConfirm">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <polyline points="3 6 5 6 21 6"/>
            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
          </svg>
          <span>从文件夹删除</span>
        </div>
      </div>
      
      <!-- 删除确认对话框 -->
      <div
        v-if="deleteConfirm.show"
        class="delete-confirm-dialog"
        :style="{ left: deleteConfirm.x + 'px', top: deleteConfirm.y + 'px' }"
        @click.stop
      >
        <div class="confirm-buttons">
          <button class="confirm-btn cancel-btn" @click="cancelDelete">取消</button>
          <button class="confirm-btn ok-btn" @click="confirmDelete">确定</button>
        </div>
      </div>
    </div>
  </div>
  <BookMetadataDialog :book="editingBook" @close="editingBook = null" />
</template>

<script setup lang="ts">
import { ref, computed, nextTick, onMounted, onUnmounted, watch } from 'vue'
import { useBookStore } from '@/stores/bookStore'
import * as bookApi from '@/api/books'
import type { Book } from '@/api/books'
import BookCover from '@/components/BookCover.vue'
import BookMetadataDialog from '@/components/BookMetadataDialog.vue'
import { removeReadingPosition } from '@/utils/readingProgress'

const props = withDefaults(defineProps<{
  embedded?: boolean
}>(), {
  embedded: false,
})

const emit = defineEmits<{
  select: [bookId: number]
}>()

const embedded = computed(() => props.embedded)

const bookStore = useBookStore()

const selectedTag = ref('')
const titleQuery = ref('')
const editingBook = ref<Book | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const booksContainer = ref<HTMLElement | null>(null)
const visibleCovers = ref(new Set<number>())
let coverObserver: IntersectionObserver | null = null

// 右键菜单
const contextMenu = ref({
  show: false,
  x: 0,
  y: 0,
  book: null as any
})

// 删除确认对话框
const deleteConfirm = ref({
  show: false,
  x: 0,
  y: 0,
  book: null as any
})

const filteredBooks = computed(() => bookStore.filteredBooks || [])
const books = computed(() => bookStore.books || [])
const categories = computed(() => bookStore.categories || {})
const categoryList = computed(() => {
  const cats = bookStore.categoryList || []
  return Array.isArray(cats) ? cats : []
})
const selectedCategory = computed(() => bookStore.selectedCategory || '')
const currentBook = computed(() => bookStore.currentBook)
const loading = computed(() => bookStore.loading || false)

// 获取文件格式的优先级（数字越小优先级越高）
function getFormatPriority(format: string): number {
  const fmt = (format || '').toLowerCase()
  
  // PDF 优先显示（优先级 1）
  if (fmt === 'pdf') {
    return 1
  }
  
  // TXT、HTML、MD 等文本格式排在最后（优先级 3）
  if (['txt', 'html', 'htm', 'md', 'markdown'].includes(fmt)) {
    return 3
  }
  
  // 其他格式（EPUB、AZW3、MOBI等）排在中间（优先级 2）
  return 2
}

// 显示的图书列表（优先显示搜索结果，并按格式排序）
const displayBooks = computed(() => {
  const source = filteredBooks.value
  const taggedBooks = selectedTag.value
    ? source.filter((book) => (book.tags || []).includes(selectedTag.value))
    : source
  const needle = titleQuery.value.trim().toLowerCase()
  const booksToShow = needle
    ? taggedBooks.filter((book) => (book.title || '').toLowerCase().includes(needle))
    : taggedBooks
  
  // 按格式优先级排序，同优先级按标题排序
  return [...booksToShow].sort((a, b) => {
    const priorityA = getFormatPriority(a.file_format || '')
    const priorityB = getFormatPriority(b.file_format || '')
    
    // 先按格式优先级排序
    if (priorityA !== priorityB) {
      return priorityA - priorityB
    }
    
    // 同优先级按标题排序
    const titleA = (a.title || '').toLowerCase()
    const titleB = (b.title || '').toLowerCase()
    return titleA.localeCompare(titleB, 'zh-CN')
  })
})

function handleRightClick(event: MouseEvent, book: any) {
  event.stopPropagation()
  
  // 计算菜单位置，确保不超出屏幕边界
  const menuWidth = 200
  const menuHeight = 120
  let x = event.clientX
  let y = event.clientY
  
  // 如果右边界超出，调整到左侧
  if (x + menuWidth > window.innerWidth) {
    x = window.innerWidth - menuWidth - 10
  }
  
  // 如果下边界超出，调整到上方
  if (y + menuHeight > window.innerHeight) {
    y = window.innerHeight - menuHeight - 10
  }
  
  contextMenu.value = {
    show: true,
    x: Math.max(10, x),
    y: Math.max(10, y),
    book: book
  }
  
  // 关闭删除确认对话框（如果打开）
  deleteConfirm.value.show = false
}

function openMetadataEditor() {
  editingBook.value = contextMenu.value.book
  contextMenu.value.show = false
}

async function openFileLocation() {
  if (!contextMenu.value.book) return
  
  try {
    await bookApi.openFileLocation(contextMenu.value.book.id)
    // 关闭右键菜单
    contextMenu.value.show = false
  } catch (error: any) {
    alert('打开文件位置失败：' + (error.message || '未知错误'))
    contextMenu.value.show = false
  }
}

function showDeleteConfirm() {
  if (!contextMenu.value.book) return
  
  const book = contextMenu.value.book
  
  // 计算确认对话框位置（在右键菜单旁边）
  const menuWidth = 200
  const confirmWidth = 120
  const confirmHeight = 40
  let x = contextMenu.value.x + menuWidth + 10
  let y = contextMenu.value.y
  
  // 如果右边界超出，调整到菜单左侧
  if (x + confirmWidth > window.innerWidth) {
    x = contextMenu.value.x - confirmWidth - 10
  }
  
  // 如果下边界超出，调整到上方
  if (y + confirmHeight > window.innerHeight) {
    y = window.innerHeight - confirmHeight - 10
  }
  
  deleteConfirm.value = {
    show: true,
    x: Math.max(10, x),
    y: Math.max(10, y),
    book: book
  }
}

function cancelDelete() {
  deleteConfirm.value.show = false
  contextMenu.value.show = false
}

async function confirmDelete() {
  if (!deleteConfirm.value.book) return
  
  const book = deleteConfirm.value.book
  
  try {
    await bookApi.deleteBook(book.id)
    removeReadingPosition(book.id)
    
    // 关闭对话框和右键菜单
    deleteConfirm.value.show = false
    contextMenu.value.show = false
    
    // 如果删除的是当前正在阅读的图书，清除当前图书
    if (currentBook.value?.id === book.id) {
      bookStore.clearCurrentBook()
    }
    
    // 重新加载图书列表和分类
    await bookStore.fetchBooks()
    await bookStore.fetchCategories()
  } catch (error: any) {
    const errorMsg = error?.response?.data?.message || error?.message || '未知错误'
    alert('删除失败：' + errorMsg)
    deleteConfirm.value.show = false
    contextMenu.value.show = false
  }
}

// 点击其他地方关闭右键菜单和确认对话框
function handleClickOutside(event: MouseEvent) {
  if (contextMenu.value.show) {
    contextMenu.value.show = false
  }
  if (deleteConfirm.value.show) {
    deleteConfirm.value.show = false
  }
}

function observeVisibleCovers() {
  if (!coverObserver || !booksContainer.value) return
  booksContainer.value.querySelectorAll<HTMLElement>('[data-book-id]').forEach((el) => {
    coverObserver?.observe(el)
  })
}

onMounted(() => {
  document.addEventListener('click', handleClickOutside)
  coverObserver = new IntersectionObserver((entries) => {
    const next = new Set(visibleCovers.value)
    for (const entry of entries) {
      if (!entry.isIntersecting) continue
      const id = Number((entry.target as HTMLElement).dataset.bookId)
      if (id) next.add(id)
    }
    visibleCovers.value = next
  }, { rootMargin: '240px' })
  observeVisibleCovers()
  if (!bookStore.books.length) {
    bookStore.fetchCategories()
    bookStore.fetchBooks()
  }
})

onUnmounted(() => {
  document.removeEventListener('click', handleClickOutside)
  coverObserver?.disconnect()
  coverObserver = null
})

watch(displayBooks, async () => {
  await nextTick()
  observeVisibleCovers()
})

const availableTags = computed(() => {
  const counts = new Map<string, number>()
  for (const book of filteredBooks.value) {
    for (const tag of book.tags || []) {
      counts.set(tag, (counts.get(tag) || 0) + 1)
    }
  }
  return [...counts.entries()]
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => a.name.localeCompare(b.name, 'zh-CN'))
})

const emptyHint = computed(() => {
  if (titleQuery.value.trim()) return '没有找到匹配的书名'
  if (selectedTag.value) return '这个标签下暂无图书'
  return '暂无图书'
})

function selectCategory(category: string) {
  bookStore.setSelectedCategory(category)
  selectedTag.value = ''
}

function selectBook(book: any) {
  emit('select', book.id)
}

async function handleImport(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  try {
    const result = await bookStore.importBook(file)
    alert(result.message || (result.duplicate ? '图书已存在' : '导入完成'))
  } catch (error: any) {
    alert(`导入失败：${error?.message || '未知错误'}`)
  }
}

async function handleScan() {
  if (confirm('确定要扫描图书目录吗？\n这将添加新发现的图书。')) {
    try {
      const result = await bookStore.scanBooks(false)
      const message = result && typeof result === 'object'
        ? `扫描完成！\n新增：${result.added || 0} 本\n跳过重复：${result.skipped_duplicates || 0} 本`
        : '扫描完成！'
      alert(message)
    } catch (error: any) {
      const errorMsg = error?.message || error?.toString() || '未知错误'
      alert(`扫描失败：${errorMsg}\n\n请检查：\n1. 后端服务是否运行\n2. 图书目录路径是否正确\n3. 数据库连接是否正常`)
    }
  }
}

async function handleUpdate() {
  if (confirm('确定要更新书籍数据库吗？\n这将：\n- 添加新发现的图书\n- 更新已修改的图书信息\n- 删除不存在的图书记录')) {
    try {
      const result = await bookStore.scanBooks(true)
      
      // 安全地访问结果属性
      if (result && typeof result === 'object') {
        const added = result.added ?? 0
        const updated = result.updated ?? 0
        const deleted = result.deleted ?? 0
        
        const skipped = result.skipped_duplicates ?? 0
        const message = `更新完成！\n\n新增：${added} 本\n更新：${updated} 本\n删除：${deleted} 本\n跳过重复：${skipped} 本\n\n总计：${added + updated + deleted} 本图书已处理`
        alert(message)
      } else {
        alert('更新完成，但无法获取详细信息')
      }
    } catch (error: any) {
      // 提取详细的错误信息
      let errorMsg = '未知错误'
      
      if (error?.message) {
        errorMsg = error.message
      } else if (typeof error === 'string') {
        errorMsg = error
      } else if (error?.toString) {
        errorMsg = error.toString()
      }
      
      // 根据错误类型提供更具体的提示
      let suggestion = ''
      if (errorMsg.includes('超时') || errorMsg.includes('timeout')) {
        suggestion = '扫描大量图书需要较长时间，请：\n- 检查后端控制台是否仍在处理\n- 等待操作完成后再试\n- 如果确实超时，可以考虑分批扫描'
      } else if (errorMsg.includes('无法连接')) {
        suggestion = '请检查：\n- 后端服务是否运行（http://localhost:5000）\n- 后端控制台是否有错误信息\n- 防火墙是否阻止连接'
      } else {
        suggestion = '请检查：\n- 后端控制台的错误信息\n- 图书目录路径是否正确\n- 数据库连接是否正常'
      }
      
      alert(`更新失败：${errorMsg}\n\n${suggestion}`)
    }
  }
}
</script>

<style scoped>
.book-list {
  height: auto;
  display: flex;
  flex-direction: column;
  background: #f5f5f5;
  border: 1px solid #e6ddd2;
  border-radius: 14px;
  overflow: hidden;
}

.book-list.embedded {
  background: transparent;
  border: 0;
  border-radius: 0;
  overflow: visible;
}

.section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
}

.section-head h2 {
  margin: 0;
  font-size: 18px;
}

.catalog-count {
  color: #74695d;
  font-size: 13px;
}

.catalog-search {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 12px 16px 0;
  padding: 0 12px;
  border: 1px solid #ddd;
  border-radius: 999px;
  background: white;
}

.book-list.embedded .catalog-search {
  margin: 12px 0 0;
  border-color: #e0d6c8;
}

.catalog-search-label {
  color: #74695d;
  font-size: 12px;
  flex-shrink: 0;
}

.catalog-search input {
  flex: 1;
  border: 0;
  outline: none;
  height: 36px;
  font: inherit;
  font-size: 13px;
  background: transparent;
}

.book-list-header {
  padding: 16px;
  border-bottom: 1px solid #ddd;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  background: white;
}

.book-list-header h2 {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
}

.header-actions {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.close-btn {
  width: 32px;
  height: 32px;
  padding: 0;
  background: #f0f0f0;
  border: 1px solid #ddd;
  border-radius: 4px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s;
  color: #666;
}

.close-btn:hover {
  background: #e0e0e0;
  color: #333;
}

.close-btn svg {
  display: block;
}

.file-input {
  display: none;
}

.import-btn,
.scan-btn,
.update-btn {
  padding: 6px 12px;
  background: #42b983;
  color: white;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
}

.scan-btn:hover:not(:disabled),
.update-btn:hover:not(:disabled) {
  background: #35a372;
}

.scan-btn:disabled,
.update-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.update-btn {
  background: #007bff;
}

.update-btn:hover:not(:disabled) {
  background: #0056b3;
}

.search-container {
  padding: 12px 16px;
  background: white;
  border-bottom: 1px solid #ddd;
}

.search-box {
  position: relative;
  display: flex;
  align-items: center;
}

.search-icon {
  position: absolute;
  left: 12px;
  color: #999;
  pointer-events: none;
}

.search-input {
  width: 100%;
  padding: 8px 12px 8px 36px;
  border: 1px solid #ddd;
  border-radius: 4px;
  font-size: 13px;
  outline: none;
  transition: all 0.2s;
}

.search-input:focus {
  border-color: #42b983;
  box-shadow: 0 0 0 2px rgba(66, 185, 131, 0.1);
}

.clear-search-btn {
  position: absolute;
  right: 8px;
  width: 24px;
  height: 24px;
  padding: 0;
  background: transparent;
  border: none;
  border-radius: 50%;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #999;
  transition: all 0.2s;
}

.clear-search-btn:hover {
  background: #f0f0f0;
  color: #666;
}

.search-result-info {
  margin-top: 8px;
  font-size: 12px;
  color: #666;
  padding: 4px 0;
}

.search-result-info::before {
  content: '🔍 ';
  margin-right: 4px;
}

.categories {
  padding: 12px 16px;
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  background: white;
  border-bottom: 1px solid #ddd;
}

.book-list.embedded .categories {
  padding: 16px 0 0;
  background: transparent;
  border-bottom: 0;
}

.category-btn {
  padding: 6px 12px;
  background: #f0f0f0;
  border: 1px solid #ddd;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
  transition: all 0.2s;
}

.book-list.embedded .category-btn {
  background: white;
  border-color: #e0d6c8;
  border-radius: 999px;
  color: #5d564e;
}

.category-btn:hover {
  background: #e0e0e0;
}

.book-list.embedded .category-btn:hover {
  background: #efe7dc;
}

.category-btn.active {
  background: #42b983;
  color: white;
  border-color: #42b983;
}

.book-list.embedded .category-btn.active {
  background: #2f6f52;
  border-color: #2f6f52;
  color: white;
}

.count {
  font-size: 11px;
  opacity: 0.8;
}

.books-container {
  max-height: 70vh;
  overflow-y: auto;
  padding: 8px;
}

.book-list.embedded .books-container {
  max-height: none;
  overflow: visible;
  padding: 8px 0 0;
}

.loading,
.empty {
  text-align: center;
  padding: 40px 20px;
  color: #999;
}

.books {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.book-item {
  display: grid;
  grid-template-columns: 48px 1fr;
  gap: 12px;
  align-items: center;
  padding: 12px;
  background: white;
  border: 1px solid #e0e0e0;
  border-radius: 4px;
  cursor: pointer;
  transition: all 0.2s;
}

.book-list.embedded .book-item {
  padding: 10px 0;
  background: transparent;
  border: 0;
  border-bottom: 1px solid #eadfce;
  border-radius: 0;
}

.book-item:hover {
  border-color: #42b983;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
}

.book-list.embedded .book-item:hover {
  box-shadow: none;
}

.book-item.active {
  border-color: #42b983;
  background: #e8f5e9;
}

.book-list.embedded .book-item.active {
  background: transparent;
}

.book-cover-slot,
.cover-placeholder {
  width: 48px;
  height: 68px;
}

.cover-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 6px;
  background: #efe6da;
  color: #74695d;
  font-size: 11px;
}

.book-cover-slot :deep(.cover-fallback) {
  align-items: center;
  justify-content: center;
  padding: 4px;
}

.book-cover-slot :deep(.cover-fallback strong) {
  display: none;
}

.book-cover-slot :deep(.cover-fallback span) {
  font-size: 11px;
  letter-spacing: 0.04em;
}

.book-copy {
  min-width: 0;
}

.book-title {
  display: block;
  font-size: 14px;
  font-weight: 500;
  margin-bottom: 6px;
  color: #333;
}

.book-list.embedded .book-title {
  color: #2b2723;
  font-weight: 600;
}

.book-title mark {
  background: #ffeb3b;
  color: #333;
  padding: 0 2px;
  font-weight: 600;
  border-radius: 2px;
}

.tag-filters {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 8px 12px 0;
}

.book-list.embedded .tag-filters {
  padding: 12px 0 0;
}

.tag-filter {
  border: 1px solid #ddd;
  background: white;
  border-radius: 999px;
  padding: 3px 8px;
  font-size: 12px;
  cursor: pointer;
  color: #555;
}

.book-list.embedded .tag-filter {
  border-color: #e0d6c8;
  color: #5d564e;
}

.tag-filter.active {
  background: #42b983;
  border-color: #42b983;
  color: white;
}

.book-list.embedded .tag-filter.active {
  background: #2f6f52;
  border-color: #2f6f52;
  color: white;
}

.book-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 12px;
  color: #666;
}

.favorite-mark,
.tag {
  color: #8a6a12;
}

.tag {
  background: #fff6df;
  border-radius: 999px;
  padding: 0 6px;
}

.author {
  color: #42b983;
}

.book-list.embedded .author {
  color: #2f6f52;
}

.category {
  color: #666;
}

.format {
  color: #999;
  font-size: 11px;
}

.context-menu {
  position: fixed;
  background: white;
  border: 1px solid #ddd;
  border-radius: 4px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
  z-index: 1000;
  min-width: 200px;
  overflow: hidden;
}

.context-menu-item {
  padding: 10px 16px;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 14px;
  color: #333;
  transition: background 0.2s;
}

.context-menu-item:hover {
  background: #f5f5f5;
}

.context-menu-item svg {
  color: #666;
  flex-shrink: 0;
}

.context-menu-item span {
  flex: 1;
}

.context-menu-item.delete-item {
  color: #d32f2f;
}

.context-menu-item.delete-item:hover {
  background: #ffebee;
}

.context-menu-item.delete-item svg {
  color: #d32f2f;
}

.delete-confirm-dialog {
  position: fixed;
  background: white;
  border: 1px solid #ddd;
  border-radius: 4px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
  z-index: 1001;
  padding: 8px;
}

.confirm-buttons {
  display: flex;
  gap: 8px;
}

.confirm-btn {
  padding: 6px 20px;
  border: 1px solid #ddd;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
  transition: all 0.2s;
  background: white;
  color: #333;
}

.confirm-btn:hover {
  background: #f5f5f5;
}

.confirm-btn.ok-btn {
  background: #d32f2f;
  color: white;
  border-color: #d32f2f;
}

.confirm-btn.ok-btn:hover {
  background: #b71c1c;
  border-color: #b71c1c;
}

.confirm-btn.cancel-btn:hover {
  background: #f5f5f5;
  border-color: #bbb;
}
</style>

