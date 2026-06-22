<script setup lang="ts">
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { useAppContext } from '../../composables/useAppContext'
import ModelPanel from '../panels/ModelPanel.vue'
import SkillsPanel from '../panels/SkillsPanel.vue'
import ToolsPanel from '../panels/ToolsPanel.vue'
import SchedulerPanel from '../panels/SchedulerPanel.vue'
import type { ModelConfigRaw } from '../../types'
import { navIcon } from '../../assets'

const ctx = useAppContext()

interface SettingsTab {
  id: string
  label: string
  iconId: string
}

const tabs: SettingsTab[] = [
  { id: 'model', label: '模型', iconId: 'model' },
  { id: 'skills', label: '技能', iconId: 'skills' },
  { id: 'tools', label: '工具', iconId: 'tools' },
  { id: 'tokens', label: '用量', iconId: 'tokens' },
  { id: 'scheduler', label: '定时', iconId: 'scheduler' },
  { id: 'configs', label: '配置', iconId: 'configs' },
  { id: 'knowledge', label: '知识', iconId: 'memory' },
  { id: 'mcp', label: 'MCP', iconId: 'mcp' },
]

const activeTab = ref('model')

/* Slide direction tracking for tab switch animation */
const slideDir = ref<'fwd' | 'bwd'>('fwd')
watch(activeTab, (newId, oldId) => {
  const oldIdx = tabs.findIndex(t => t.id === oldId)
  const newIdx = tabs.findIndex(t => t.id === newId)
  slideDir.value = newIdx > oldIdx ? 'fwd' : 'bwd'
})

/* Lazy-loaded heavy panels */
const TokensPanel = defineAsyncComponent(() => import('../../views/TokensView.vue'))
const ConfigsPanel = defineAsyncComponent(() => import('../../views/ConfigsView.vue'))
const KnowledgePanel = defineAsyncComponent(() => import('../../views/KnowledgeView.vue'))
const McpPanel = defineAsyncComponent(() => import('../../views/McpView.vue'))

/* Model panel handlers */
function onModelSave(config: ModelConfigRaw) {
  void ctx.runSafely(() => ctx.saveModelConfig(config))
}
function onModelRefresh() {
  void ctx.runSafely(() => ctx.refreshAll())
}

/* Skills panel handlers */
function onSkillLoad(name: string) {
  void ctx.runSafely(() => ctx.loadSkill(name))
}
function onSkillNew(name: string) {
  ctx.startNewSkill(name)
}
function onSkillSave(content: string) {
  void ctx.runSafely(() => ctx.saveSkill(content))
}
function onSkillDelete(name: string) {
  void ctx.runSafely(() => ctx.deleteSkill(name))
}
async function onSkillImport(formData: FormData) {
  await ctx.runSafely(async () => {
    await ctx.importSkill(formData)
  })
}
</script>

<template>
  <div class="settings-overlay" @click.self="$emit('close')">
    <div class="settings-panel">
      <!-- Header -->
      <div class="settings-panel-head">
        <div class="flex min-w-0 items-center gap-2">
          <span class="settings-panel-icon">
            <img :src="navIcon('configs', true)" alt="" width="18" height="18" />
          </span>
          <div class="min-w-0">
            <h2 class="settings-panel-title">CONFIG</h2>
            <p class="settings-panel-sub">模型 · 技能 · 工具 · 系统</p>
          </div>
        </div>
        <button
          class="settings-panel-close"
          title="关闭"
          @click="$emit('close')"
        >✕</button>
      </div>

      <!-- Tab bar -->
      <div class="settings-tab-bar" role="tablist" aria-label="配置模块">
        <button
          v-for="tab in tabs"
          :key="tab.id"
          class="settings-tab"
          :class="{ active: activeTab === tab.id }"
          :aria-selected="activeTab === tab.id"
          role="tab"
          @click="activeTab = tab.id"
        >
          <span class="settings-tab-icon">
            <img :src="navIcon(tab.iconId, activeTab === tab.id)" alt="" width="18" height="18" />
          </span>
          <span class="settings-tab-label">{{ tab.label }}</span>
        </button>
      </div>

      <!-- Tab content -->
      <div class="settings-panel-body">
        <Transition :name="slideDir" mode="out-in">
          <!-- Model -->
          <div v-if="activeTab === 'model'" key="model" class="settings-content">
            <ModelPanel
              :payload="ctx.boot.value?.modelConfig || null"
              @save="onModelSave"
              @error="ctx.showToast"
              @refresh="onModelRefresh"
            />
          </div>

          <!-- Skills -->
          <div v-else-if="activeTab === 'skills'" key="skills" class="settings-content">
            <SkillsPanel
              :skills="ctx.boot.value?.skills || []"
              :active-skill="ctx.activeSkill.value"
              :content="ctx.skillContent.value"
              @load="onSkillLoad"
              @new="onSkillNew"
              @save="onSkillSave"
              @delete="onSkillDelete"
              @import="onSkillImport"
            />
          </div>

          <!-- Tools -->
          <div v-else-if="activeTab === 'tools'" key="tools" class="settings-content">
            <ToolsPanel :tools="ctx.boot.value?.tools || []" />
          </div>

          <!-- Tokens (lazy) -->
          <div v-else-if="activeTab === 'tokens'" key="tokens" class="settings-content">
            <Suspense>
              <TokensPanel />
              <template #fallback>
                <div class="settings-loading">加载中...</div>
              </template>
            </Suspense>
          </div>

          <!-- Scheduler -->
          <div v-else-if="activeTab === 'scheduler'" key="scheduler" class="settings-content">
            <SchedulerPanel />
          </div>

          <!-- Configs (lazy) -->
          <div v-else-if="activeTab === 'configs'" key="configs" class="settings-content">
            <Suspense>
              <ConfigsPanel />
              <template #fallback>
                <div class="settings-loading">加载中...</div>
              </template>
            </Suspense>
          </div>

          <!-- Knowledge (lazy) -->
          <div v-else-if="activeTab === 'knowledge'" key="knowledge" class="settings-content">
            <Suspense>
              <KnowledgePanel />
              <template #fallback>
                <div class="settings-loading">加载中...</div>
              </template>
            </Suspense>
          </div>

          <!-- MCP (lazy) -->
          <div v-else-if="activeTab === 'mcp'" key="mcp" class="settings-content">
            <Suspense>
              <McpPanel />
              <template #fallback>
                <div class="settings-loading">加载中...</div>
              </template>
            </Suspense>
          </div>
        </Transition>
      </div>
    </div>
  </div>
</template>
