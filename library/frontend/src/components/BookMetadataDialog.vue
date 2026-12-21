<template>
  <div v-if="book" class="metadata-mask" @click.self="emit('close')">
    <form class="metadata-dialog" @submit.prevent="save">
      <div class="dialog-header">
        <h3>编辑资料</h3>
        <button type="button" class="icon-btn" @click="emit('close')">关闭</button>
      </div>

      <label>
        书名
        <input v-model="form.title" required maxlength="255" />
      </label>
      <div class="form-row">
        <label>
          作者
          <input v-model="form.author" maxlength="100" />
        </label>
        <label>
          分类
          <select v-model="form.category">
            <option value="">未分类</option>
            <option v-for="category in categories" :key="category" :value="category">
              {{ category }}
            </option>
          </select>
        </label>
      </div>
      <div class="form-row">
        <label>
          年代
          <input v-model="form.year" inputmode="numeric" maxlength="4" placeholder="例如 1986" />
        </label>
        <label>
          国家
          <input v-model="form.country" maxlength="50" />
        </label>
      </div>
      <div class="form-row">
        <label>
          出版社
          <input v-model="form.publisher" maxlength="100" />
        </label>
        <label>
          ISBN
          <input v-model="form.isbn" maxlength="32" />
        </label>
      </div>
      <label>
        语言
        <input v-model="form.language" maxlength="40" />
      </label>
      <label>
        简介
        <textarea v-model="form.description" rows="4" maxlength="2000"></textarea>
      </label>

      <div class="tag-editor">
        <span>标签</span>
        <div class="tag-list">
          <button
            v-for="tag in form.tags"
            :key="tag"
            type="button"
            class="tag-chip"
            @click="removeTag(tag)"
          >
            {{ tag }} ×
          </button>
          <input
            v-model="tagInput"
            maxlength="40"
            placeholder="输入后回车添加"
            @keydown.enter.prevent="addTag"
          />
        </div>
      </div>

      <label class="favorite-line">
        <input v-model="form.favorited" type="checkbox" />
        收藏这本书
      </label>

      <p v-if="error" class="form-error">{{ error }}</p>
      <div class="dialog-actions">
        <button type="button" @click="emit('close')">取消</button>
        <button type="submit" class="primary" :disabled="saving">
          {{ saving ? '保存中...' : '保存' }}
        </button>
      </div>
    </form>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import type { Book } from '@/api/books'
import { useBookStore } from '@/stores/bookStore'

const props = defineProps<{ book: Book | null }>()
const emit = defineEmits<{ close: [] }>()

const categories = ['文学', '金融', '科技', '历史', '艺术']
const bookStore = useBookStore()
const tagInput = ref('')
const saving = ref(false)
const error = ref('')
const form = reactive({
  title: '',
  author: '',
  category: '',
  year: '',
  country: '',
  publisher: '',
  isbn: '',
  language: '',
  description: '',
  tags: [] as string[],
  favorited: false,
})

watch(
  () => props.book,
  (book) => {
    if (!book) return
    form.title = book.title || ''
    form.author = book.author || ''
    form.category = book.category || ''
    form.year = book.year ? String(book.year) : ''
    form.country = book.country || ''
    form.publisher = book.publisher || ''
    form.isbn = book.isbn || ''
    form.language = book.language || ''
    form.description = book.description || ''
    form.tags = [...(book.tags || [])]
    form.favorited = book.favorited_at != null
    tagInput.value = ''
    error.value = ''
  },
  { immediate: true },
)

function addTag() {
  const name = tagInput.value.trim()
  if (!name) return
  if (!form.tags.includes(name)) {
    form.tags.push(name)
  }
  tagInput.value = ''
}

function removeTag(tag: string) {
  form.tags = form.tags.filter((item) => item !== tag)
}

async function save() {
  if (!props.book) return
  if (form.year.trim() && !/^\d+$/.test(form.year.trim())) {
    error.value = '年代必须是数字'
    return
  }
  addTag()
  saving.value = true
  error.value = ''
  try {
    await bookStore.saveBookDetails(props.book.id, {
      title: form.title.trim(),
      author: form.author,
      category: form.category,
      year: form.year.trim() ? Number(form.year) : null,
      country: form.country,
      publisher: form.publisher,
      isbn: form.isbn,
      language: form.language,
      description: form.description,
      tags: [...form.tags],
      favorited: form.favorited,
    })
    emit('close')
  } catch (err: any) {
    error.value = err?.response?.data?.message || err?.message || '保存失败'
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.metadata-mask {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.35);
  z-index: 2000;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
}

.metadata-dialog {
  width: min(560px, 100%);
  max-height: min(86vh, 760px);
  overflow: auto;
  background: #fff;
  border-radius: 12px;
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.dialog-header,
.dialog-actions {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.dialog-header h3 {
  margin: 0;
}

label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
  color: #444;
}

input,
select,
textarea {
  border: 1px solid #ddd;
  border-radius: 6px;
  padding: 8px 10px;
  font: inherit;
  color: #222;
}

.form-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.tag-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.tag-chip,
.icon-btn,
.dialog-actions button {
  border: 1px solid #ddd;
  background: #f7f7f7;
  border-radius: 999px;
  padding: 4px 10px;
  cursor: pointer;
}

.tag-list input {
  flex: 1;
  min-width: 140px;
  border-radius: 6px;
}

.favorite-line {
  flex-direction: row;
  align-items: center;
}

.form-error {
  margin: 0;
  color: #c0392b;
  font-size: 13px;
}

.primary {
  background: #42b983;
  color: white;
  border-color: #42b983;
}
</style>
