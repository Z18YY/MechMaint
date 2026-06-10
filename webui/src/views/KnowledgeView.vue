<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api/http'
import type { RagSearchPayload, RagStatusPayload } from '../types'
import { formatNumber } from '../utils/format'
import { actionAssets } from '../assets'

const loading = ref(true)
const error = ref('')
const status = ref<RagStatusPayload | null>(null)
const query = ref('')
const searching = ref(false)
const searchResult = ref<RagSearchPayload | null>(null)

const categories = computed(() => status.value?.sources.categories || [])

onMounted(() => {
  void refresh()
})

async function refresh() {
  try {
    loading.value = true
    error.value = ''
    status.value = await api<RagStatusPayload>('/api/rag')
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  } finally {
    loading.value = false
  }
}

async function runSearch() {
  const text = query.value.trim()
  if (!text) return
  try {
    searching.value = true
    searchResult.value = await api<RagSearchPayload>('/api/rag/search', {
      method: 'POST',
      body: JSON.stringify({ query: text, topK: 5 }),
    })
  } catch (err) {
    searchResult.value = {
      ok: false,
      message: err instanceof Error ? err.message : String(err),
      hits: [],
    }
  } finally {
    searching.value = false
  }
}

function score(value: unknown) {
  const num = typeof value === 'number' ? value : Number(value || 0)
  return num.toFixed(3)
}
</script>

<template>
  <section class="main-view">
    <header class="view-head">
      <div class="min-w-0">
        <h1>知识库 · RAG</h1>
        <p>当前本地 JSONL 知识源、混合检索索引与只读检索试跑</p>
      </div>
      <button class="tool-button asset-button refresh-action" title="刷新" @click="refresh">
        <img class="action-icon" :src="actionAssets.refresh" alt="" width="26" height="26" />
        <span>刷新</span>
      </button>
    </header>

    <div class="view-body">
      <div v-if="loading" class="empty-note">正在读取知识库状态...</div>
      <div v-else-if="error" class="editor error-panel">
        <div class="editor-title">知识库状态读取失败</div>
        <div class="empty-note">{{ error }}</div>
      </div>

      <template v-else-if="status">
        <section class="editor">
          <div class="editor-title">索引状态</div>
          <div class="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div class="stat-card">
              <span>知识条目</span>
              <strong>{{ formatNumber(status.sources.totalRecords) }}</strong>
            </div>
          </div>
        </section>

        <section class="editor">
          <div class="editor-title">知识分类</div>
          <div class="table-like">
            <div class="table-row table-head">
              <span>类别</span>
              <span>条目数</span>
              <span>来源文件</span>
            </div>
            <div v-for="item in categories" :key="item.category" class="table-row">
              <span>{{ item.label }}</span>
              <span>{{ formatNumber(item.records) }}</span>
              <span>{{ item.files.join(', ') }}</span>
            </div>
          </div>
        </section>

        <section class="editor">
          <div class="editor-title">检索试跑</div>
          <div class="flex gap-2">
            <input
              v-model="query"
              class="field-input"
              placeholder="例如：转子不平衡 相位差"
              @keyup.enter="runSearch"
            />
            <button class="tool-button ink" :disabled="searching || !query.trim()" @click="runSearch">
              {{ searching ? '检索中' : '检索' }}
            </button>
          </div>
          <div v-if="searchResult" class="mt-4">
            <p class="empty-note">
              {{ searchResult.ok ? `命中 ${searchResult.hits.length} 条相关知识` : searchResult.message }}
            </p>
            <div v-for="hit in searchResult.hits" :key="hit.chunk_id" class="knowledge-hit">
              <strong>{{ hit.metadata.title || hit.chunk_id }}</strong>
              <small>
                {{ hit.metadata.category || '未分类' }} · score {{ score(hit.score) }}
                · hybrid {{ score(hit.metadata.hybrid_score) }}
                · keyword {{ score(hit.metadata.keyword_score) }}
                · semantic {{ score(hit.metadata.semantic_score) }}
              </small>
              <p>{{ hit.content }}</p>
            </div>
          </div>
        </section>
      </template>
    </div>
  </section>
</template>
