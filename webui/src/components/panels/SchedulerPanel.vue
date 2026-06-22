<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api } from '../../api/http'
import { useAppContext } from '../../composables/useAppContext'
import type { SchedulerJob, SchedulerPayload, SchedulerSchedule } from '../../types'
import { navAssets, toolIcon } from '../../assets'

const ctx = useAppContext()
const selectedId = ref('')
const loading = ref(false)
const createName = ref('')
const createMessage = ref('')
const createDeliver = ref(true)
const createDeleteAfterRun = ref(false)
const scheduleKind = ref<'at' | 'every' | 'cron'>('every')
const atLocal = ref('')
const everyMinutes = ref(60)
const cronExpr = ref('0 9 * * *')
const cronTz = ref(Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC')
const editName = ref('')
const editMessage = ref('')
const editDeliver = ref(true)

const scheduler = computed<SchedulerPayload>(() => ctx.boot.value?.scheduler || {
  status: { running: false, jobs: 0, enabled: 0, nextRunAtMs: null, lastError: null },
  jobs: [],
})
const jobs = computed(() => scheduler.value.jobs || [])
const selected = computed(() => jobs.value.find((job) => job.id === selectedId.value) || jobs.value[0] || null)
const runHistory = computed(() => {
  if (selected.value?.state?.runHistory?.length) return [...selected.value.state.runHistory].reverse()
  return jobs.value
    .flatMap((job) => (job.state?.runHistory || []).map((run) => ({ ...run, jobName: job.name, jobId: job.id })))
    .sort((a, b) => Number(b.runAtMs || 0) - Number(a.runAtMs || 0))
    .slice(0, 40)
})
const enabledCount = computed(() => scheduler.value.status?.enabled || 0)
const nextRunLabel = computed(() => formatMs(scheduler.value.status?.nextRunAtMs))

watch(jobs, () => {
  if (!selectedId.value && jobs.value.length) selectedId.value = jobs.value[0].id
  if (selectedId.value && !jobs.value.some((job) => job.id === selectedId.value)) selectedId.value = jobs.value[0]?.id || ''
}, { immediate: true })

watch(selected, (job) => {
  editName.value = job?.name || ''
  editMessage.value = job?.payload?.message || ''
  editDeliver.value = job?.payload?.deliver !== false
}, { immediate: true })

async function refreshScheduler() {
  loading.value = true
  try {
    const payload = await api<SchedulerPayload>('/api/scheduler')
    if (ctx.boot.value) ctx.boot.value.scheduler = payload
  } finally {
    loading.value = false
  }
}

async function createJob() {
  if (!createMessage.value.trim()) return
  loading.value = true
  try {
    const result = await api<{ job: SchedulerJob; scheduler: SchedulerPayload }>('/api/scheduler/jobs', {
      method: 'POST',
      body: JSON.stringify({
        name: createName.value.trim() || defaultJobName(),
        schedule: buildCreateSchedule(),
        payload: {
          kind: 'agent_turn',
          message: createMessage.value.trim(),
          deliver: createDeliver.value,
        },
        deleteAfterRun: createDeleteAfterRun.value,
      }),
    })
    if (ctx.boot.value) ctx.boot.value.scheduler = result.scheduler
    selectedId.value = result.job.id
    createName.value = ''
    createMessage.value = ''
    ctx.showToast(`定时任务已创建：${result.job.name}`)
  } finally {
    loading.value = false
  }
}

async function saveSelected() {
  if (!selected.value) return
  loading.value = true
  try {
    const result = await api<{ job: SchedulerJob; scheduler: SchedulerPayload }>(
      `/api/scheduler/jobs/${encodeURIComponent(selected.value.id)}`,
      {
        method: 'PATCH',
        body: JSON.stringify({
          name: editName.value.trim() || selected.value.name,
          payload: {
            ...selected.value.payload,
            kind: 'agent_turn',
            message: editMessage.value.trim(),
            deliver: editDeliver.value,
          },
        }),
      },
    )
    if (ctx.boot.value) ctx.boot.value.scheduler = result.scheduler
    ctx.showToast('定时任务已保存')
  } finally {
    loading.value = false
  }
}

async function runSelected() {
  if (!selected.value) return
  await schedulerAction(selected.value, 'run', '已手动运行任务')
}

async function pauseSelected() {
  if (!selected.value) return
  await schedulerAction(selected.value, 'pause', '任务已暂停')
}

async function resumeSelected() {
  if (!selected.value) return
  await schedulerAction(selected.value, 'resume', '任务已恢复')
}

async function deleteSelected() {
  if (!selected.value || selected.value.protected) return
  if (!window.confirm(`删除定时任务「${selected.value.name}」？删除后不可撤销。`)) return
  loading.value = true
  try {
    const result = await api<{ deleted: string; scheduler: SchedulerPayload }>(
      `/api/scheduler/jobs/${encodeURIComponent(selected.value.id)}`,
      { method: 'DELETE' },
    )
    if (ctx.boot.value) ctx.boot.value.scheduler = result.scheduler
    selectedId.value = jobs.value[0]?.id || ''
    ctx.showToast('定时任务已删除')
  } finally {
    loading.value = false
  }
}

async function schedulerAction(job: SchedulerJob, action: 'run' | 'pause' | 'resume', toast: string) {
  loading.value = true
  try {
    const result = await api<{ scheduler: SchedulerPayload }>(
      `/api/scheduler/jobs/${encodeURIComponent(job.id)}/${action}`,
      { method: 'POST', body: JSON.stringify({}) },
    )
    if (ctx.boot.value) ctx.boot.value.scheduler = result.scheduler
    ctx.showToast(toast)
  } finally {
    loading.value = false
  }
}

function buildCreateSchedule(): SchedulerSchedule {
  if (scheduleKind.value === 'at') {
    return { kind: 'at', atMs: atLocal.value ? new Date(atLocal.value).getTime() : Date.now() + 60 * 60 * 1000 }
  }
  if (scheduleKind.value === 'cron') {
    return { kind: 'cron', expr: cronExpr.value.trim() || '0 9 * * *', tz: cronTz.value.trim() || 'UTC' }
  }
  return { kind: 'every', everyMs: Math.max(1, Number(everyMinutes.value || 1)) * 60 * 1000 }
}

function defaultJobName() {
  return '主 Agent 任务'
}

function scheduleLabel(job: SchedulerJob) {
  const schedule = job.schedule || { kind: 'every' }
  if (schedule.kind === 'at') return `指定时间：${formatMs(schedule.atMs)}`
  if (schedule.kind === 'cron') return `Cron：${schedule.expr || '-'} · ${schedule.tz || '本地时区'}`
  return `每隔 ${formatDuration(schedule.everyMs || 0)}`
}

function payloadLabel(job: SchedulerJob) {
  if (job.payload.kind === 'system_event') return '系统事件'
  if (job.payload.kind !== 'agent_turn') return `未知载荷 · ${job.payload.kind}`
  return '主 Agent 任务'
}

function statusLabel(job: SchedulerJob) {
  if (!job.enabled) return '已暂停'
  if (job.state?.lastStatus === 'error') return '异常'
  if (job.protected) return '受保护'
  return '已启用'
}

function statusClass(job: SchedulerJob) {
  return ['scheduler-job-row', { active: job.id === selected.value?.id, paused: !job.enabled, error: job.state?.lastStatus === 'error' }]
}

function runStatusLabel(status?: string) {
  if (status === 'ok') return '成功'
  if (status === 'error') return '失败'
  if (status === 'skipped') return '已跳过'
  if (status === 'cancelled') return '已取消'
  if (status === 'running') return '运行中'
  return status || '-'
}

function formatDuration(ms?: number) {
  const value = Math.max(0, Number(ms || 0))
  if (value >= 60_000) return `${Math.round(value / 60_000)} 分钟`
  if (value >= 1000) return `${Math.round(value / 1000)} 秒`
  return `${value} 毫秒`
}

function formatMs(ms?: number | null) {
  if (!ms) return '-'
  return new Date(ms).toLocaleString('zh-CN', { hour12: false })
}
</script>

<template>
  <div class="panel-content scheduler-panel">
    <div class="scheduler-layout">
      <section class="scheduler-roster">
        <div class="scheduler-section-head">
          <div>
            <h2>任务</h2>
            <p>{{ jobs.length }} 个任务 · {{ enabledCount }} 个已启用</p>
          </div>
          <button
            class="icon-button"
            title="刷新任务列表"
            aria-label="刷新任务列表"
            :disabled="loading"
            @click="refreshScheduler"
          >
            ↻
          </button>
        </div>

        <div class="scheduler-summary">
          <div>
            <span>下次运行</span>
            <strong>{{ nextRunLabel }}</strong>
          </div>
          <div>
            <span>服务状态</span>
            <strong>{{ scheduler.status.running ? '运行中' : '已停止' }}</strong>
          </div>
        </div>

        <div class="scheduler-job-list">
          <button
            v-for="job in jobs"
            :key="job.id"
            :class="statusClass(job)"
            :aria-current="job.id === selected?.id ? 'true' : undefined"
            :aria-label="`选择任务：${job.name}，${statusLabel(job)}，${scheduleLabel(job)}`"
            @click="selectedId = job.id"
          >
            <img class="scheduler-job-icon" :src="navAssets.schedulerActive" alt="" width="42" height="42" />
            <span class="scheduler-job-main">
              <span class="scheduler-job-title-row">
                <strong :title="job.name">{{ job.name }}</strong>
                <em>{{ statusLabel(job) }}</em>
              </span>
              <span class="scheduler-job-meta">
                <small class="scheduler-job-schedule" :title="scheduleLabel(job)">{{ scheduleLabel(job) }}</small>
                <small class="scheduler-job-kind">{{ payloadLabel(job) }}</small>
              </span>
            </span>
          </button>
          <div v-if="!jobs.length" class="scheduler-empty">
            <strong>还没有定时任务</strong>
            <span>填写下方任务内容并创建后，会出现在这里供你选择和管理。</span>
          </div>
        </div>

        <form class="scheduler-create" @submit.prevent="createJob">
          <div class="scheduler-create-head">
            <strong>新建任务</strong>
            <span>左侧用于创建和选择，中间查看运行记录，右侧编辑详情。</span>
          </div>
          <div class="scheduler-form-row">
            <label class="sr-only" for="scheduler-create-name">任务名称</label>
            <input id="scheduler-create-name" v-model="createName" placeholder="任务名称" autocomplete="off" />
            <span class="scheduler-kind-pill">主 Agent 任务</span>
          </div>
          <label class="sr-only" for="scheduler-create-message">任务内容或提示词</label>
          <textarea id="scheduler-create-message" v-model="createMessage" rows="3" placeholder="任务内容 / 提示词" />
          <div class="scheduler-form-row">
            <label class="sr-only" for="scheduler-create-kind">计划类型</label>
            <select id="scheduler-create-kind" v-model="scheduleKind">
              <option value="every">每隔</option>
              <option value="at">指定时间</option>
              <option value="cron">Cron 表达式</option>
            </select>
            <input v-if="scheduleKind === 'every'" v-model.number="everyMinutes" min="1" type="number" />
            <input v-else-if="scheduleKind === 'at'" v-model="atLocal" type="datetime-local" />
            <input v-else v-model="cronExpr" placeholder="0 9 * * *" />
          </div>
          <input v-if="scheduleKind === 'cron'" v-model="cronTz" placeholder="Asia/Shanghai" />
          <label class="scheduler-check"><input v-model="createDeliver" type="checkbox" /> 将运行结果显示到当前对话</label>
          <label class="scheduler-check"><input v-model="createDeleteAfterRun" type="checkbox" /> 一次性任务运行后删除</label>
          <button class="tool-button wide ink" :disabled="loading || !createMessage.trim()">
            {{ loading ? '处理中...' : '创建任务' }}
          </button>
        </form>
      </section>

      <section class="scheduler-timeline">
        <div class="scheduler-section-head">
          <div>
            <h2>{{ selected?.name || '运行历史' }}</h2>
            <p>{{ selected ? `${selected.id} · ${payloadLabel(selected)}` : '最近运行记录' }}</p>
          </div>
          <span v-if="selected" class="scheduler-status-pill" :class="{ working: selected.enabled, error: selected.state?.lastStatus === 'error' }">
            {{ statusLabel(selected) }}
          </span>
        </div>

        <div class="scheduler-run-scroll">
          <article
            v-for="run in runHistory"
            :key="`${run.runAtMs}-${run.status}-${run.error || ''}`"
            class="scheduler-run"
            :class="run.status"
          >
            <div class="scheduler-message-top">
              <strong>{{ 'jobName' in run ? run.jobName : selected?.name || '定时任务' }}</strong>
              <span>{{ formatMs(run.runAtMs) }}</span>
            </div>
            <p>{{ runStatusLabel(run.status) }} · {{ formatDuration(run.durationMs) }}</p>
            <small v-if="run.error">{{ run.error }}</small>
          </article>
          <div v-if="!runHistory.length" class="scheduler-empty">
            <img :src="navAssets.schedulerActive" alt="" width="96" height="96" />
            <strong>尚无运行记录</strong>
            <span>手动运行或等待下次触发后，任务结果会显示在这里。</span>
          </div>
        </div>
      </section>

      <aside class="scheduler-detail">
        <div class="scheduler-section-head">
          <div>
            <h2>任务详情</h2>
            <p>{{ selected ? scheduleLabel(selected) : '选择一个任务' }}</p>
          </div>
        </div>

        <div v-if="selected" class="scheduler-detail-body">
          <div class="scheduler-stamp">
            <img :src="navAssets.schedulerActive" alt="" width="64" height="64" />
            <div class="min-w-0">
              <strong>{{ selected.name }}</strong>
              <span>{{ selected.protected ? '受保护任务' : selected.id }}</span>
            </div>
          </div>

          <div class="scheduler-meta-grid">
            <span><b>计划</b>{{ scheduleLabel(selected) }}</span>
            <span><b>载荷</b>{{ payloadLabel(selected) }}</span>
            <span><b>下次</b>{{ formatMs(selected.state?.nextRunAtMs) }}</span>
            <span><b>上次</b>{{ runStatusLabel(selected.state?.lastStatus || undefined) }}</span>
          </div>

          <label class="form-row">
            <span class="form-label">任务名称</span>
            <input v-model="editName" autocomplete="off" />
          </label>
          <label class="form-row">
            <span class="form-label">任务内容</span>
            <textarea v-model="editMessage" rows="5" placeholder="任务内容" />
          </label>
          <label class="scheduler-check"><input v-model="editDeliver" type="checkbox" /> 将运行结果显示到当前对话</label>

          <div class="scheduler-tool-cloud">
            <span><img :src="toolIcon('scheduler')" alt="" width="18" height="18" /> 定时任务</span>
            <span>{{ selected.deleteAfterRun ? '运行后删除' : '持续保留' }}</span>
            <span>{{ payloadLabel(selected) }}</span>
          </div>

          <div class="scheduler-action-grid">
            <button class="tool-button ink" :disabled="loading || selected.protected" @click="saveSelected">
              {{ loading ? '保存中...' : '保存' }}
            </button>
            <button class="tool-button" :disabled="loading" @click="runSelected">
              {{ loading ? '运行中...' : '运行' }}
            </button>
            <button v-if="selected.enabled" class="tool-button" :disabled="loading" @click="pauseSelected">暂停</button>
            <button v-else class="tool-button" :disabled="loading" @click="resumeSelected">恢复</button>
            <button
              class="tool-button danger"
              :disabled="loading || selected.protected"
              aria-label="删除当前定时任务"
              @click="deleteSelected"
            >
              删除
            </button>
          </div>

          <div v-if="selected.state?.lastError" class="scheduler-error">{{ selected.state.lastError }}</div>
        </div>

        <div v-else class="scheduler-detail-body muted">
          <p>还没有登记定时任务。创建任务后，这里会显示计划、载荷、下次运行和操作按钮。</p>
        </div>
      </aside>
    </div>
  </div>
</template>
