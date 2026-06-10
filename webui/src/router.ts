import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/chat' },
  {
    path: '/chat',
    name: 'chat',
    component: () => import('./views/ChatView.vue'),
    meta: { label: 'Chat', hint: '诊断对话' },
  },
  {
    path: '/model',
    name: 'model',
    component: () => import('./views/ModelView.vue'),
    meta: { label: 'Model', hint: '模型厂家' },
  },
  {
    path: '/tokens',
    name: 'tokens',
    component: () => import('./views/TokensView.vue'),
    meta: { label: 'Tokens', hint: 'Token 使用量' },
  },
  {
    path: '/skills/:name?',
    name: 'skills',
    component: () => import('./views/SkillsView.vue'),
    meta: { label: 'Skills', hint: '技能包' },
  },
  {
    path: '/tools',
    name: 'tools',
    component: () => import('./views/ToolsView.vue'),
    meta: { label: 'Tools', hint: '工具权限' },
  },
  {
    path: '/knowledge',
    name: 'knowledge',
    component: () => import('./views/KnowledgeView.vue'),
    meta: { label: '知识库', hint: 'RAG 检索' },
  },
  {
    path: '/scheduler',
    name: 'scheduler',
    component: () => import('./views/SchedulerView.vue'),
    meta: { label: '定时任务', hint: '定时任务' },
  },
  {
    path: '/configs',
    name: 'configs',
    component: () => import('./views/ConfigsView.vue'),
    meta: { label: '配置文件', hint: '配置文件' },
  },
  {
    path: '/mcp',
    name: 'mcp',
    component: () => import('./views/McpView.vue'),
    meta: { label: 'MCP', hint: '外部工具' },
  },
  {
    path: '/memory',
    name: 'memory',
    component: () => import('./views/MemoryView.vue'),
    meta: { label: 'Memory', hint: '记忆层' },
  },
  { path: '/:pathMatch(.*)*', redirect: '/chat' },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
})

export const navOrder = ['chat', 'model', 'tokens', 'skills', 'tools', 'knowledge', 'scheduler', 'configs', 'mcp', 'memory'] as const
export type NavRouteName = (typeof navOrder)[number]
