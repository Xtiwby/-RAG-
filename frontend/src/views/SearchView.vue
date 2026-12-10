<script setup>
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import { labelOf } from '../ui'
import RetrievalDetails from '../components/RetrievalDetails.vue'
import SearchOriginalPreview from '../components/SearchOriginalPreview.vue'
import { embeddingLabel, localModelFallbackLabel, rerankLabel, retrievalModes } from '../retrieval'

const query = ref('')
const mode = ref('hybrid')
const kbs = ref([])
const knowledgeBaseId = ref(null)
const rerank = ref(true)
const data = ref(null)
const activeChunk = ref(null)
const loading = ref(false)
const error = ref('')
const activeResult = computed(() => data.value?.results.find(item => item.chunk_id === activeChunk.value))

onMounted(async () => {
  try {
    const [bases, state] = await Promise.all([api('/api/knowledge-bases'), api('/api/model-status')])
    kbs.value = bases
    mode.value = state.retrieval.mode
    rerank.value = state.retrieval.rerank
  } catch (err) {
    error.value = err.message
  }
})

async function run() {
  loading.value = true
  error.value = ''
  try {
    data.value = await api('/api/search', {
      method: 'POST',
      body: JSON.stringify({
        query: query.value,
        mode: mode.value,
        knowledge_base_ids: knowledgeBaseId.value === null ? [] : [knowledgeBaseId.value],
        rerank: rerank.value,
      }),
    })
    activeChunk.value = data.value.results[0]?.chunk_id ?? null
  } catch (err) {
    error.value = err.message
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="page-stack">
    <div class="page-intro">
      <div><h2>知识检索</h2><p>从已授权知识库中查找相关原文，并直接查看命中位置。</p></div>
    </div>
    <form class="card search-console" @submit.prevent="run">
      <div class="search-row">
        <input v-model="query" aria-label="检索问题" class="input" placeholder="输入问题或关键词" required />
        <button class="primary-button" :disabled="loading">{{ loading ? '检索中…' : '开始检索' }}</button>
      </div>
      <div class="search-options">
        <label class="field">检索模式
          <select v-model="mode" class="select">
            <option v-for="item in retrievalModes" :key="item.value" :value="item.value">{{ item.label }}</option>
          </select>
        </label>
        <label class="field">知识库范围
          <select v-model="knowledgeBaseId" class="select">
            <option :value="null">全部授权知识库</option>
            <option v-for="kb in kbs" :key="kb.id" :value="kb.id">{{ kb.name }}</option>
          </select>
        </label>
        <label class="field">重排
          <select v-model="rerank" class="select">
            <option :value="true">启用重排（按系统配置）</option>
            <option :value="false">关闭重排</option>
          </select>
        </label>
      </div>
    </form>
    <div v-if="error" class="error-banner">{{ error }}</div>
    <div v-if="data" class="card">
      <div class="card-header">
        <div>
          <h3>检索结果</h3>
          <p>找到 {{ data.total }} 条相关原文 · {{ data.elapsed_ms }} ms · {{ labelOf(data.pipeline.effective_mode || data.mode) }}</p>
          <p v-if="data.pipeline.local_model_fallback" role="status">{{localModelFallbackLabel(data.pipeline.local_model_fallback)}}</p>
        </div>
      </div>
      <div class="card-body">
        <details class="retrieval-details"><summary>查看检索过程</summary><div class="retrieval-details-body"><p>向量：{{ embeddingLabel(data.pipeline.embedding) }} · 重排：{{ rerankLabel(data.pipeline.rerank) }}</p><RetrievalDetails :pipeline="data.pipeline" /></div></details>
        <div v-if="activeResult" class="result-layout">
          <div class="result-list" role="group" aria-label="选择检索结果">
            <button v-for="(item, index) in data.results" :key="item.chunk_id" type="button"
              class="search-result result-option" :aria-pressed="item.chunk_id === activeChunk"
              @click="activeChunk = item.chunk_id">
              <strong>{{ index + 1 }}. {{ item.name }}</strong>
              <span class="result-score">{{ item.version }} · {{ item.kind === 'adjacent-context' ? '相邻原文' : `相关度 ${item.relevance}` }}</span>
              <small>{{ item.section || '未标章节' }} · 原文片段</small>
            </button>
          </div>
          <SearchOriginalPreview :key="activeResult.chunk_id" :result="activeResult" />
        </div>
        <div v-else class="empty">没有找到足够相关的可用片段</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.search-console { padding: 22px; display: grid; gap: 18px; }
.search-row { display: flex; gap: 12px; }
.search-row input { flex: 1; min-width: 0; }
.search-row button { flex-shrink: 0; }
.search-options { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.result-layout { display: grid; grid-template-columns: minmax(0, 240px) minmax(0, 1fr); align-items: start; gap: 14px; }
.result-list { max-height: 70vh; overflow: auto; }
.retrieval-details{margin:0 0 14px;border:1px solid var(--line);border-radius:7px;background:#fafbfd}.retrieval-details summary{cursor:pointer;padding:10px 12px;color:#53647b;font-size:12px}.retrieval-details-body{padding:0 12px 12px}.retrieval-details-body>p{margin:0 0 8px;color:var(--muted);font-size:12px}
.result-option { width: 100%; padding: 12px; gap: 4px; background: white; color: inherit; cursor: pointer; text-align: left; overflow-wrap: anywhere; }
.result-option:hover, .result-option[aria-pressed='true'] { border-color: var(--primary); background: var(--primary-soft); }
.result-option small { color: var(--muted); }
@media (max-width: 900px) {
  .result-layout { grid-template-columns: minmax(0, 1fr); }
  .result-list { max-height: 220px; }
}
@media (max-width: 680px) {
  .search-options { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 450px) {
  .search-console { padding: 16px; }
  .search-row { flex-direction: column; }
}
</style>
