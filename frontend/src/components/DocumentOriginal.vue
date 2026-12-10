<script setup>
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { highlightHtmlCitation } from '../html-citation.mjs'
import { originalFile, presentationPreviewFile, wordPreviewFile, spreadsheetPreviewFile } from '../api'

const props = defineProps({
  citationText: { type: String, default: '' },
  highlightQuotes: { type: Array, default: () => [] },
  documentId: { type: Number, required: true },
  fileType: { type: String, required: true },
  page: { type: Number, default: 1 },
  startSeconds: { type: Number, default: 0 },
})
const mediaTypes = {
  pdf: 'application/pdf', png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', webp: 'image/webp',
  bmp: 'image/bmp', tif: 'image/tiff', tiff: 'image/tiff', gif: 'image/gif',
  mp3: 'audio/mpeg', m4a: 'audio/mp4', wav: 'audio/wav', ogg: 'audio/ogg', flac: 'audio/flac', aac: 'audio/aac',
  mp4: 'video/mp4', mov: 'video/quicktime', mkv: 'video/x-matroska', webm: 'video/webm', avi: 'video/x-msvideo',
}
const isImage = mediaTypes[props.fileType]?.startsWith('image/')
const isPresentation = ['ppt', 'pptx'].includes(props.fileType)
const isWord = ['doc', 'docx'].includes(props.fileType)
const isSpreadsheet = ['xls', 'xlsx'].includes(props.fileType)
const mediaType = isPresentation || isWord || isSpreadsheet ? 'application/pdf' : mediaTypes[props.fileType]
const isAudio = Boolean(mediaType?.startsWith('audio/'))
const isVideo = Boolean(mediaType?.startsWith('video/'))
const isMedia = isAudio || isVideo
const isWeb = ['md', 'html', 'htm'].includes(props.fileType)
const supported = Boolean(mediaType || isWeb || ['txt', 'csv', 'json'].includes(props.fileType))
const loading = ref(false)
const error = ref('')
const url = ref('')
const text = ref('')
const web = ref('')
const mediaElement = ref(null)
const webFrame = ref(null)
function locateWebCitation() {
  requestAnimationFrame(() => {
    const frame = webFrame.value, page = frame?.contentDocument
    const mark = page?.getElementById('rag-citation-target'), scroll = page?.scrollingElement
    if (mark && scroll) scroll.scrollTop = Math.max(0, scroll.scrollTop + mark.getBoundingClientRect().top - frame.clientHeight / 3)
  })
}
let controller

onMounted(() => { if (supported) load() })
onUnmounted(() => {
  controller?.abort()
  if (url.value) URL.revokeObjectURL(url.value)
})

async function load() {
  if (loading.value) return
  if (url.value) URL.revokeObjectURL(url.value)
  url.value = ''
  loading.value = true
  error.value = ''
  controller = new AbortController()
  const { signal } = controller
  try {
    const fetchFile = isPresentation ? presentationPreviewFile : isWord ? wordPreviewFile : isSpreadsheet ? spreadsheetPreviewFile : originalFile
    const file = await fetchFile(props.documentId, signal)
    if (signal.aborted) return
    if (mediaType) {
      url.value = URL.createObjectURL(file.slice(0, file.size, mediaType))
      return
    }
    if (file.size > 8 * 1024 * 1024) throw new Error('文件较大，请下载原文件查看。')
    const bytes = await file.arrayBuffer()
    if (signal.aborted) return
    const source = decodeText(bytes)
    if (!isWeb) {
      text.value = source
      return
    }
    const markdown = props.fileType === 'md'
    let html = source
    let quotes = props.highlightQuotes, context = props.citationText
    let typesetMath
    if (markdown) {
      const { parseMarkdownPreview, typesetMarkdownMath } = await import('../markdown-preview.mjs')
      html = parseMarkdownPreview(source)
      typesetMath = typesetMarkdownMath
      // Match visible text, not Markdown delimiters, link URLs or table pipes.
      const visible = value => {
        const page = document.implementation.createHTMLDocument()
        page.body.innerHTML = parseMarkdownPreview(value)
        page.querySelectorAll('script,style').forEach(element => element.remove())
        return page.body.textContent || ''
      }
      quotes = quotes.map(visible)
      context = visible(context)
    }
    if (!markdown) {
      const { renderHtmlCharts } = await import('../html-charts.mjs')
      html = await renderHtmlCharts(html)
    }
    if (!signal.aborted) {
      const content = isolatedPage(html, markdown, quotes, context, typesetMath)
      web.value = content
    }
  } catch (err) {
    if (!signal.aborted) error.value = err.message || '无法预览原文件。'
  } finally {
    if (!signal.aborted) loading.value = false
  }
}

function seek() {
  const element = mediaElement.value
  if (!element || element.readyState < 1 || !Number.isFinite(props.startSeconds)) return
  const end = Number.isFinite(element.duration) ? Math.max(0, element.duration - 0.01) : Infinity
  element.currentTime = Math.min(Math.max(0, props.startSeconds), end)
}
watch(() => props.startSeconds, seek)

function decodeText(bytes) {
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes)
  } catch {
    return new TextDecoder('gb18030').decode(bytes)
  }
}

function isolatedPage(html, markdown, quotes, context, typesetMath) {
  // Uploaded scripts remain disabled by both sandbox and CSP. Parent access
  // is used only to scroll to locally inserted citation marks. Remove directives
  // before composing the frame, and apply CSP before any uploaded content.
  const page = document.implementation.createHTMLDocument()
  page.documentElement.innerHTML = html
  page.querySelectorAll('base, meta[http-equiv], script, iframe, object, embed')
    .forEach(element => element.remove())
  highlightHtmlCitation(page, quotes, context)
  typesetMath?.(page)
  const markdownStyle = markdown ? `<style>
    body{max-width:880px;margin:32px auto;padding:0 24px;font:16px/1.75 system-ui,sans-serif;color:#1e293b;overflow-wrap:anywhere}
    h1,h2,h3,h4{line-height:1.3;margin-top:1.5em} h1,h2{padding-bottom:.3em;border-bottom:1px solid #dfe5ec}
    pre{overflow:auto;padding:14px;background:#f4f6f9} blockquote{margin-inline:0;padding-inline-start:1em;border-inline-start:3px solid #ccd6e3}
    table{border-collapse:collapse}th,td{padding:6px 12px;border:1px solid #dfe5ec}img{max-width:100%}
    .rag-math-block{overflow-x:auto;margin:1em 0;padding:.2em}
  </style>` : ''
  page.head.insertAdjacentHTML('afterbegin', `<meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta name="referrer" content="no-referrer">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
    <style>.rag-citation-mark{background:#ffe36e!important;color:inherit!important;border-radius:2px;box-shadow:0 0 0 2px #ffe36e;scroll-margin:80px}:root{--color-text-primary:#1e293b;--color-text-secondary:#526274;--color-text-tertiary:#69798a;--color-background-primary:#fff;--color-background-secondary:#f4f6f9;--color-border-tertiary:#dbe2ea;--border-radius-md:8px;--border-radius-lg:12px;--color-background-danger:#fee2e2;--color-text-danger:#991b1b;--color-background-success:#dcfce7;--color-text-success:#166534;--color-background-info:#dbeafe;--color-text-info:#1e40af}body{margin:16px;font-family:system-ui,sans-serif;color:var(--color-text-primary)}img,svg{max-width:100%}@media(max-width:560px){.two-col{grid-template-columns:1fr!important}}</style>
    ${markdownStyle}`)
  return '<!doctype html>' + page.documentElement.outerHTML
}
</script>

<template>
  <section class="card original-preview" aria-label="原文件预览">
    <p v-if="!supported" class="preview-status">此格式请下载原文件，用对应的应用打开查看原始版式。</p>
    <p v-else-if="loading" class="preview-status" role="status">{{ isPresentation ? '正在生成幻灯片预览…' : isWord ? '正在生成 Word 原文预览…' : isSpreadsheet ? '正在生成 Excel 原文预览…' : '正在加载原文件…' }}</p>
    <div v-else-if="error" class="preview-status">
      <p role="alert">{{ error }}</p>
      <button type="button" class="secondary-button" @click="load">重试预览</button>
    </div>
    <template v-else-if="url">
      <div class="preview-actions">
        <a :href="isImage||isMedia ? url : url+'#page='+page" target="_blank" rel="noopener noreferrer" class="secondary-button">在新标签页打开</a>
      </div>
      <video v-if="isVideo" ref="mediaElement" :src="url" controls preload="metadata" playsinline @loadedmetadata="seek" @error="error='浏览器无法播放此视频编码，请下载原文件或转换为兼容的 MP4 后上传。'"/>
      <audio v-else-if="isAudio" ref="mediaElement" :src="url" controls preload="metadata" @loadedmetadata="seek" @error="error='浏览器无法播放此音频，请下载原文件查看。'"/>
      <img v-else-if="isImage" :src="url" alt="文档原图" @error="error='无法显示原图，请下载原文件查看。'"/>
      <iframe v-else :src="url+'#page='+page" :title="isPresentation ? '幻灯片预览' : isWord ? 'Word 原文预览' : isSpreadsheet ? 'Excel 原文预览' : 'PDF 原文件'"/>
    </template>
    <iframe v-else-if="isWeb" ref="webFrame" :srcdoc="web" sandbox="allow-same-origin" @load="locateWebCitation" referrerpolicy="no-referrer" title="原文排版预览"/>
    <pre v-else class="original-text">{{ text }}</pre>
  </section>
</template>

<style scoped>
.original-preview { overflow: hidden; }
.preview-status { padding: 20px; margin: 0; }
.preview-actions { display: flex; justify-content: flex-end; padding: 10px 14px; border-bottom: 1px solid var(--border); }
.original-preview iframe { display: block; width: 100%; height: max(400px, 72vh); border: 0; }
.original-preview img { display: block; max-width: 100%; max-height: 80vh; height: auto; margin: 0 auto; }
.original-preview video { display: block; width: 100%; max-height: 76vh; background: #0b1220; }
.original-preview audio { display: block; width: 100%; padding: 18px; }
.original-text { margin: 0; padding: 22px; max-height: 72vh; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.75; }
</style>
