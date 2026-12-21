<template>
  <div class="book-cover">
    <img v-if="src" :src="src" :alt="title" />
    <div v-else class="cover-fallback">
      <span>{{ formatLabel }}</span>
      <strong>{{ title }}</strong>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { getBookCoverUrl, getBookFileUrl } from '@/api/books'
import { getDocument, GlobalWorkerOptions } from 'pdfjs-dist'
import pdfWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'

GlobalWorkerOptions.workerSrc = pdfWorker

const props = defineProps<{
  bookId: number
  title: string
  format?: string
}>()

const src = ref('')
const formatLabel = (props.format || '书').slice(0, 4).toUpperCase()

async function loadCover() {
  src.value = ''
  const coverUrl = getBookCoverUrl(props.bookId)
  try {
    const response = await fetch(coverUrl)
    if (response.ok) {
      const blob = await response.blob()
      src.value = URL.createObjectURL(blob)
      return
    }
  } catch {
    // 没有现成封面时继续尝试绘制 PDF 第一页
  }

  if ((props.format || '').toLowerCase() !== 'pdf') return
  try {
    const doc = await getDocument({ url: getBookFileUrl(props.bookId) }).promise
    const page = await doc.getPage(1)
    const viewport = page.getViewport({ scale: 0.35 })
    const canvas = document.createElement('canvas')
    canvas.width = Math.floor(viewport.width)
    canvas.height = Math.floor(viewport.height)
    await page.render({ canvas, viewport }).promise
    src.value = canvas.toDataURL('image/jpeg', 0.82)
    await doc.destroy()
  } catch (error) {
    console.error('绘制封面失败:', error)
  }
}

onMounted(loadCover)
watch(() => props.bookId, loadCover)
</script>

<style scoped>
.book-cover,
.book-cover img,
.cover-fallback {
  width: 100%;
  height: 100%;
}

.book-cover {
  overflow: hidden;
  border-radius: 6px;
  background: #efe6da;
}

.book-cover img {
  display: block;
  object-fit: cover;
}

.cover-fallback {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: 10px 8px;
  background: #7a3030;
  color: #fff8ef;
}

.cover-fallback span {
  font-size: 10px;
  letter-spacing: 0.06em;
}

.cover-fallback strong {
  font-size: 12px;
  line-height: 1.35;
  display: -webkit-box;
  -webkit-line-clamp: 4;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
