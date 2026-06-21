<script setup lang="ts">
import { computed, inject, ref, type Ref } from 'vue'
import { useRoute } from 'vue-router'
import { useAppContext } from '../../composables/useAppContext'
import { actionAssets, brandAssets, navIcon } from '../../assets'

const ctx = useAppContext()
const route = useRoute()

// Activity drawer and Settings panel state from App.vue
const activityOpen = inject<Ref<boolean>>('activityOpen', ref(false))
const settingsOpen = inject<Ref<boolean>>('settingsOpen', ref(false))
const railExpanded = inject<Ref<boolean>>('railExpanded', ref(false))
const toggleRail = inject<() => void>('toggleRail', () => {})

const current = computed(() => ctx.boot.value?.modelConfig?.current)

const statusLabel = computed(() => {
  if (ctx.busy.value) return '运行中'
  if (ctx.status.value === 'error') return '错误'
  return '就绪'
})

interface NavItem {
  id: string
  label: string
  route?: string
  action?: () => void
  badge?: number
}

const navItems = computed<NavItem[]>(() => [
  {
    id: 'chat',
    label: '对话',
    route: '/chat',
  },
  {
    id: 'activity',
    label: '动态',
    action: () => { activityOpen.value = !activityOpen.value },
  },
  {
    id: 'settings',
    label: '配置',
    action: () => { settingsOpen.value = !settingsOpen.value },
  },
  {
    id: 'memory',
    label: '记忆',
    route: '/memory',
  },
])

function isActive(item: NavItem): boolean {
  if (item.id === 'chat') return route.name === 'chat' || route.path === '/'
  if (item.id === 'activity') return activityOpen.value
  if (item.id === 'settings') return settingsOpen.value
  if (item.id === 'memory') return route.name === 'memory'
  return false
}

function handleNav(item: NavItem) {
  if (item.action) {
    item.action()
  }
}

function itemIcon(item: NavItem) {
  if (item.id === 'activity') return isActive(item) ? actionAssets.statusBusy : actionAssets.statusOnline
  if (item.id === 'settings') return navIcon('configs', isActive(item))
  return navIcon(item.id, isActive(item))
}
</script>

<template>
  <aside class="nav-rail">
    <!-- Logo -->
    <div class="rail-logo" title="MechDiag-Agent">
      <img class="rail-logo-img" :src="brandAssets.logoXjtu" alt="MD" />
    </div>

    <!-- Status indicator -->
    <div class="rail-status-strip" :title="`Status: ${statusLabel} · ${current?.provider || ''}`">
      <span class="status-dot-indicator" :class="ctx.busy.value ? 'busy' : ctx.status.value === 'error' ? 'error' : 'idle'" />
    </div>

    <!-- Navigation items -->
    <nav class="rail-nav-items" aria-label="Primary navigation">
      <template v-for="item in navItems" :key="item.id">
        <router-link
          v-if="item.route"
          :to="item.route"
          class="rail-nav-btn"
          :class="{ active: isActive(item) }"
          :title="item.label"
        >
          <img class="rail-nav-icon" :src="itemIcon(item)" alt="" aria-hidden="true" />
          <span class="rail-nav-label">{{ item.label }}</span>
        </router-link>
        <button
          v-else
          class="rail-nav-btn"
          :class="{ active: isActive(item) }"
          :title="item.label"
          @click="handleNav(item)"
        >
          <img class="rail-nav-icon" :src="itemIcon(item)" alt="" aria-hidden="true" />
          <span class="rail-nav-label">{{ item.label }}</span>
        </button>
      </template>
    </nav>

    <!-- Bottom: expand + clear -->
    <div class="rail-bottom">
      <button
        class="rail-expand-btn"
        :title="railExpanded ? '收起侧栏' : '展开侧栏'"
        @click="toggleRail"
      >
        <span class="rail-nav-icon rail-chevron" :style="{ transform: railExpanded ? 'rotate(180deg)' : 'none', transition: 'transform 220ms ease' }">‹</span>
        <span v-if="railExpanded" class="rail-expand-label">收起</span>
      </button>
      <button
        class="rail-clear-btn"
        title="清空当前屏幕"
        @click="ctx.clearChat()"
      >
        <img class="rail-nav-icon" :src="actionAssets.clear" alt="" aria-hidden="true" />
      </button>
    </div>
  </aside>
</template>
