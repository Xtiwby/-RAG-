<script setup>
import { onMounted, onUnmounted, ref, nextTick } from 'vue'
import { api, originalFile } from '../api'
const props = defineProps({ documentId: Number, citation: Object, quotes: { type: Array, default: () => [] } })
const url = ref(''), boxes = ref([]), loading = ref(true), error = ref(''), imageError = ref('')
const viewer = ref(null), image = ref(null)
const controller = new AbortController()
let imageReady = false
async function focusHighlight() {
  await nextTick()
  if (!imageReady || !boxes.value.length || !viewer.value || !image.value) return
  viewer.value.scrollTop = Math.max(0, boxes.value[0].top * image.value.clientHeight - viewer.value.clientHeight / 3)
}
function loaded() { imageReady = true; focusHighlight() }
onMounted(async () => {
  const signal = controller.signal
  await Promise.all([
    originalFile(props.documentId, signal).then(file => {
      if (!signal.aborted) url.value = URL.createObjectURL(file)
    }).catch(err => { if (!signal.aborted) imageError.value = err.message }),
    api(`/api/documents/${props.documentId}/image-highlights`, {
      method: 'POST', signal, body: JSON.stringify({ chunk_id: props.citation.id, quotes: props.quotes }),
    }).then(result => {
      if (!signal.aborted) { boxes.value = result.boxes; focusHighlight() }
    }).catch(err => { if (!signal.aborted) error.value = err.message })
      .finally(() => { if (!signal.aborted) loading.value = false }),
  ])
})
onUnmounted(() => { controller.abort(); if (url.value) URL.revokeObjectURL(url.value) })
</script>
<template>
  <section class="image-citation" aria-label="图片引用高亮">
    <div class="image-actions"><a v-if="url" :href="url" target="_blank" rel="noopener noreferrer" class="secondary-button">打开原图</a></div>
    <p class="muted" role="status">{{ loading ? '正在定位图片中的引用文字…' : boxes.length ? '已在原图中高亮可匹配的引用文字。' : '未能可靠定位引用文字，以下显示原图。' }}</p>
    <p v-if="error" class="muted">{{ error }}</p>
    <p v-if="imageError" class="error-banner" role="alert">{{ imageError }}</p>
    <div ref="viewer" class="image-scroll" tabindex="0" aria-label="原图及引用高亮">
      <div v-if="url" class="image-sheet">
        <img ref="image" :src="url" alt="引用原图片" @load="loaded" @error="imageError='无法显示原图，请下载原文件查看。'"/>
        <span v-for="(box, index) in boxes" :key="index" class="image-highlight" aria-hidden="true"
          :style="{left:box.left*100+'%',top:box.top*100+'%',width:box.width*100+'%',height:box.height*100+'%'}"/>
      </div>
    </div>
  </section>
</template>
<style scoped>
.image-actions{display:flex;justify-content:flex-end;margin:10px 0}
.image-scroll{max-height:72vh;overflow:auto;background:#edf1f5}
.image-sheet{position:relative;isolation:isolate}
.image-sheet img{display:block;width:100%;height:auto}
.image-highlight{position:absolute;background:#ffdb4d88;mix-blend-mode:multiply;pointer-events:none;border-radius:2px}
</style>
