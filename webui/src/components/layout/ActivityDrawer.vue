<script setup lang="ts">
import { computed } from 'vue'
import { useAppContext } from '../../composables/useAppContext'
import type { ToolSegment, TodoItem, AssistantMessage } from '../../types'
import ToolEvent from '../chat/ToolEvent.vue'
import TodoPanel from '../chat/TodoPanel.vue'

const ctx = useAppContext()

/* Flatten all tool segments across all assistant messages, newest first */
const toolSegments = computed(() => {
  const out: { segment: ToolSegment; turnId: string }[] = []
  for (const msg of ctx.messages.value) {
    if (msg.role !== 'assistant') continue
    const am = msg as AssistantMessage
    for (const seg of am.segments) {
      if (seg.type === 'tool') {
        out.push({ segment: seg as ToolSegment, turnId: am.id })
      }
    }
  }
  return out
})

/* Current todos from the latest assistant message that has them */
const currentTodos = computed<TodoItem[] | null>(() => {
  for (let i = ctx.messages.value.length - 1; i >= 0; i--) {
    const msg = ctx.messages.value[i]
    if (msg.role === 'assistant' && (msg as AssistantMessage).todos?.length) {
      return (msg as AssistantMessage).todos!
    }
  }
  return null
})

/* Summary stats */
const stats = computed(() => {
  const segs = toolSegments.value.map(s => s.segment)
  return {
    total: segs.length,
    running: segs.filter(s => s.status === 'running').length,
    done: segs.filter(s => s.status === 'done').length,
    error: segs.filter(s => s.status === 'error' || s.status === 'error_aborted').length,
  }
})

function formatDuration(ms?: number): string {
  if (!ms) return ''
  if (ms < 1000) return `${ms}ms`
  return `${(ms / 1000).toFixed(1)}s`
}
</script>

<template>
  <aside class="activity-drawer">
    <!-- Header -->
    <div class="activity-drawer-head">
      <div class="flex min-w-0 items-center gap-2">
        <span class="activity-drawer-icon">AC</span>
        <div class="min-w-0">
          <h2 class="activity-drawer-title">ACTIVITY</h2>
          <p class="activity-drawer-sub">工具调用 · 任务状态</p>
        </div>
      </div>
      <button
        class="activity-drawer-close"
        title="关闭"
        @click="$emit('close')"
      >X</button>
    </div>

    <!-- Pending indicator -->
    <div v-if="ctx.busy.value" class="activity-drawer-pending">
      <span class="pending-dot" />
      <span class="truncate text-xs font-bold text-fg">{{ ctx.pending.label || '正在处理...' }}</span>
    </div>

    <!-- Stats row -->
    <div class="activity-drawer-stats">
      <div class="activity-stat">
        <strong>{{ stats.total }}</strong>
        <span>总计</span>
      </div>
      <div class="activity-stat">
        <strong class="text-ok">{{ stats.done }}</strong>
        <span>完成</span>
      </div>
      <div class="activity-stat" v-if="stats.running">
        <strong class="text-warn">{{ stats.running }}</strong>
        <span>运行中</span>
      </div>
      <div class="activity-stat" v-if="stats.error">
        <strong class="text-err">{{ stats.error }}</strong>
        <span>异常</span>
      </div>
    </div>

    <!-- Current Todos -->
    <div v-if="currentTodos" class="activity-drawer-section">
      <h3 class="activity-drawer-section-title">任务清单</h3>
      <TodoPanel :todos="currentTodos" />
    </div>

    <!-- Tool event timeline -->
    <div class="activity-drawer-timeline">
      <h3 class="activity-drawer-section-title">工具调用记录</h3>
      <div v-if="!toolSegments.length" class="activity-drawer-empty">
        暂无工具调用记录
      </div>
      <div
        v-for="{ segment, turnId } in toolSegments"
        :key="segment.id || `${turnId}-${segment.name}-${segment.startedAt}`"
        class="activity-timeline-item"
      >
        <div class="activity-timeline-connector">
          <span
            class="activity-timeline-dot"
            :class="segment.status"
          />
        </div>
        <div class="activity-timeline-content">
          <div class="activity-timeline-head">
            <span class="activity-timeline-name">{{ segment.name }}</span>
            <span
              class="activity-timeline-badge"
              :class="segment.status"
            >
              {{ segment.status === 'running' ? 'RUN' : segment.status === 'done' ? 'OK' : segment.status === 'error' ? 'ERR' : 'ABT' }}
            </span>
            <span v-if="segment.durationMs" class="activity-timeline-dur">
              {{ formatDuration(segment.durationMs) }}
            </span>
          </div>
          <p v-if="segment.summary" class="activity-timeline-summary">{{ segment.summary }}</p>

          <!-- Subagents inline -->
          <div v-if="segment.subagents?.length" class="activity-timeline-subagents">
            <div
              v-for="sub in segment.subagents"
              :key="sub.id || sub.agent_type"
              class="activity-subagent-chip"
              :class="sub.status"
            >
              <span class="activity-subagent-type">{{ sub.agent_type || sub.role || 'agent' }}</span>
              <span v-if="sub.purpose" class="activity-subagent-purpose">{{ sub.purpose }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </aside>
</template>
