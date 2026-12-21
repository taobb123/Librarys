import axios from 'axios'

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000'

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000, // 默认30秒
})

// 扫描操作使用更长的超时时间（5分钟）
const scanApi = axios.create({
  baseURL: API_BASE_URL,
  timeout: 300000, // 5分钟，用于扫描大量图书
})

export interface Book {
  id: number
  title: string
  file_path: string
  file_format: string
  file_hash?: string
  author?: string
  country?: string
  year?: number
  publisher?: string
  isbn?: string
  language?: string
  description?: string
  category?: string
  cover_path?: string
  file_size?: number
  favorited_at?: string | null
  tags?: string[]
}

export interface BookDetails {
  title: string
  author?: string
  country?: string
  year?: number | null
  publisher?: string
  isbn?: string
  language?: string
  description?: string
  category?: string
  tags?: string[]
  favorited?: boolean
}

export interface Category {
  [key: string]: number
}

export interface ReadingProgressRecord {
  format: string
  page?: number | null
  page_count?: number | null
  cfi?: string | null
  chapter?: string | null
  scroll_top?: number | null
  scroll_ratio?: number | null
  percent?: number | null
  updated_at?: string | null
  updated_at_ms?: number
}

export interface Bookmark {
  id: number
  book_id: number
  page_number?: number
  position?: string
  chapter?: string
  note?: string
  created_at: string
}

export interface ReadingNote {
  id: number
  book_id: number
  page_number?: number | null
  chapter?: string | null
  position?: string | null
  excerpt?: string | null
  content: string
  created_at: string
}

export interface ReadingActivity {
  id: number
  title: string
  author?: string
  category?: string
  file_format?: string
  progress_format?: string
  page?: number | null
  page_count?: number | null
  percent?: number | null
  cfi?: string | null
  updated_at?: string
}

export interface BookmarkExcerpt {
  id: number
  book_id: number
  book_title: string
  book_author?: string
  page_number?: number | null
  position?: string | null
  note?: string | null
  created_at?: string
}

export interface LibraryHome {
  book_count: number
  favorite_count: number
  reading_count: number
  reading_seconds: number
  categories: Category
  continue_reading: ReadingActivity | null
  recent_reading: ReadingActivity[]
  bookmarks: BookmarkExcerpt[]
}

export interface SearchHit extends Book {
  match?: string
  snippet?: string | null
}

export interface PassageNote {
  id: number
  book_id: number
  page_number?: number | null
  chapter?: string | null
  excerpt?: string | null
  content: string
}

export interface PassageHit {
  book_id: number
  title: string
  author?: string | null
  file_format?: string | null
  page_number?: number | null
  chapter?: string | null
  position?: string | null
  snippet: string
  notes: PassageNote[]
}

export interface NoteSearchHit extends PassageNote {
  title: string
  author?: string | null
  file_format?: string | null
  position?: string | null
  created_at?: string
}

export interface IndexStatus {
  total: number
  indexed: number
  pending: number
  failed: number
  chunks: number
  running: boolean
}

export interface LibrarySearchResult {
  books: SearchHit[]
  passages: PassageHit[]
  notes: NoteSearchHit[]
  index: IndexStatus
}

export interface ReaderJump {
  page?: number | null
  position?: string | null
  chapter?: string | null
  query?: string
}

export async function getLibraryHome(): Promise<LibraryHome> {
  const response = await api.get('/api/books/home')
  return response.data.data
}

export type SearchScope = 'title' | 'author' | 'category' | 'tag' | 'note' | 'passage'

export async function searchLibrary(query: string, scope?: SearchScope): Promise<LibrarySearchResult> {
  const response = await api.get('/api/books/search', { params: { q: query, scope } })
  return response.data.data
}

export async function searchBookPassages(bookId: number, query: string): Promise<PassageHit[]> {
  const response = await api.get(`/api/books/${bookId}/passages`, {
    params: { q: query },
    timeout: 120000,
  })
  return response.data.data.passages || []
}

export async function getIndexStatus(): Promise<IndexStatus> {
  const response = await api.get('/api/books/index-status')
  return response.data.data
}

export function getBookCoverUrl(bookId: number): string {
  return `${API_BASE_URL}/api/books/${bookId}/cover`
}

export async function addReadingTime(bookId: number, seconds: number): Promise<void> {
  await api.post(`/api/books/${bookId}/reading-time`, { seconds })
}

// 获取图书列表
export async function getBooks(category?: string): Promise<Book[]> {
  const params = category ? { category } : {}
  const response = await api.get('/api/books/list', { params })
  return response.data.data
}

// 获取分类列表
export async function getCategories(): Promise<Category> {
  const response = await api.get('/api/books/categories')
  return response.data.data
}

// 保存图书资料、标签和收藏状态
export async function updateBook(bookId: number, data: BookDetails): Promise<Book> {
  const response = await api.put(`/api/books/${bookId}`, data)
  if (!response.data.success) {
    throw new Error(response.data.message || '保存失败')
  }
  return response.data.data
}

// 获取图书详情
export async function getBook(bookId: number): Promise<Book> {
  const response = await api.get(`/api/books/${bookId}`)
  return response.data.data
}

// 获取图书文件URL
export function getBookFileUrl(bookId: number): string {
  return `${API_BASE_URL}/api/books/${bookId}/file`
}

// 获取图书文本内容（用于TXT等格式）
export async function getBookText(bookId: number): Promise<{
  success: boolean
  content?: string
  encoding?: string
  format?: string
  type?: string
  original_format?: string
  message?: string
}> {
  const response = await api.get(`/api/books/${bookId}/text`)
  return response.data
}

// 扫描图书目录
export async function scanBooks(update: boolean = false): Promise<{
  added: number
  updated: number
  deleted: number
  skipped_duplicates: number
  total: number
}> {
  try {
    // 使用scanApi（更长的超时时间）进行扫描操作
    const response = await scanApi.post('/api/books/scan', { update })
    
    // 检查响应是否成功
    if (!response.data.success) {
      throw new Error(response.data.message || '扫描失败')
    }
    
    // 确保返回的数据结构正确
    const data = response.data.data || {}
    return {
      added: data.added || 0,
      updated: data.updated || 0,
      deleted: data.deleted || 0,
      skipped_duplicates: data.skipped_duplicates || 0,
      total: data.total || 0
    }
  } catch (error: any) {
    // 改进错误处理，区分不同类型的错误
    if (error.response) {
      // 服务器返回了错误响应
      const errorMsg = error.response.data?.message || error.response.data?.error || '服务器错误'
      throw new Error(errorMsg)
    } else if (error.code === 'ECONNABORTED' || error.message?.includes('timeout')) {
      // 请求超时
      throw new Error('扫描操作超时（可能需要较长时间），请稍后重试或检查后端服务状态')
    } else if (error.request) {
      // 请求已发送但没有收到响应
      // 这可能是：1. 服务器未运行 2. 网络问题 3. 操作超时
      throw new Error('无法连接到服务器或操作超时。请检查：1) 后端服务是否运行在 http://localhost:5000  2) 网络连接是否正常  3) 如果图书数量很多，可能需要更长时间')
    } else {
      // 其他错误
      throw new Error(error.message || '扫描失败，请重试')
    }
  }
}

export async function getReadingProgress(bookId: number): Promise<ReadingProgressRecord | null> {
  const response = await api.get(`/api/books/${bookId}/progress`)
  return response.data.data || null
}

export async function saveReadingProgress(
  bookId: number,
  data: ReadingProgressRecord
): Promise<void> {
  await api.put(`/api/books/${bookId}/progress`, data)
}

export async function deleteReadingProgress(bookId: number): Promise<void> {
  await api.delete(`/api/books/${bookId}/progress`)
}

// 获取书签列表
export async function getBookmarks(bookId: number): Promise<Bookmark[]> {
  const response = await api.get(`/api/books/${bookId}/bookmarks`)
  return response.data.data
}

// 创建书签
export async function createBookmark(
  bookId: number,
  data: { page_number?: number; position?: string; note?: string; chapter?: string }
): Promise<Bookmark> {
  const response = await api.post(`/api/books/${bookId}/bookmarks`, data)
  return response.data.data
}

// 更新书签
export async function updateBookmark(
  bookmarkId: number,
  data: { page_number?: number; position?: string; note?: string }
): Promise<void> {
  await api.put(`/api/books/bookmarks/${bookmarkId}`, data)
}

// 删除书签
export async function deleteBookmark(bookmarkId: number): Promise<void> {
  await api.delete(`/api/books/bookmarks/${bookmarkId}`)
}

export async function getNotes(bookId: number): Promise<ReadingNote[]> {
  const response = await api.get(`/api/books/${bookId}/notes`)
  return response.data.data
}

export async function createNote(
  bookId: number,
  data: {
    content: string
    excerpt?: string
    page_number?: number
    chapter?: string
    position?: string
  }
): Promise<ReadingNote> {
  const response = await api.post(`/api/books/${bookId}/notes`, data)
  return response.data.data
}

export async function deleteNote(noteId: number): Promise<void> {
  await api.delete(`/api/books/notes/${noteId}`)
}

// 在资源管理器中打开文件位置
export async function openFileLocation(bookId: number): Promise<void> {
  await api.post(`/api/books/${bookId}/open-location`)
}

// 从文件夹删除图书
export async function deleteBook(bookId: number): Promise<void> {
  await api.delete(`/api/books/${bookId}`)
}

// 导入一本图书。内容重复时返回已有记录。
export async function importBook(file: File): Promise<{
  duplicate: boolean
  book: Book
  message: string
}> {
  const form = new FormData()
  form.append('file', file)
  const response = await scanApi.post('/api/books/import', form)
  if (!response.data.success) {
    throw new Error(response.data.message || '导入失败')
  }
  return response.data.data
}

// 切换图书收藏状态
export async function toggleFavorite(bookId: number): Promise<{ is_favorited: boolean }> {
  const response = await api.post(`/api/books/${bookId}/favorite`)
  return response.data.data
}

// 获取图书收藏状态
export async function getFavoriteStatus(bookId: number): Promise<{ is_favorited: boolean }> {
  const response = await api.get(`/api/books/${bookId}/favorite`)
  return response.data.data
}

