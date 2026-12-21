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
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { resolveCoverBlob } from '@/utils/coverCache'

const props = defineProps<{
  bookId: number
  title: string
  format?: string
}>()

const src = ref('')
const formatLabel = (props.format || '书').slice(0, 4).toUpperCase()
let objectUrl = ''
let loadToken = 0

function revokeObjectUrl() {
  if (!objectUrl) return
  URL.revokeObjectURL(objectUrl)
  objectUrl = ''
}

async function loadCover() {
  const token = ++loadToken
  src.value = ''
  revokeObjectUrl()
  const blob = await resolveCoverBlob(props.bookId, props.format)
  if (token !== loadToken || !blob) return
  objectUrl = URL.createObjectURL(blob)
  src.value = objectUrl
}

onMounted(loadCover)
watch(() => props.bookId, loadCover)
onUnmounted(() => {
  loadToken += 1
  revokeObjectUrl()
})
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
