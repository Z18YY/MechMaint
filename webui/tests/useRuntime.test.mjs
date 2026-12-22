import assert from 'node:assert/strict'
import { after, before, beforeEach, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { nextTick, ref } from 'vue'

const STORAGE_KEY = 'mechdiag-agent:runtime-view'

let vite
let useRuntime
let storage
let writes

class FakeWebSocket extends EventTarget {
  static CONNECTING = 0
  static OPEN = 1
  static last = null

  constructor() {
    super()
    this.readyState = FakeWebSocket.OPEN
    FakeWebSocket.last = this
  }

  send() {}
}

before(async () => {
  vite = await createServer({
    root: fileURLToPath(new URL('..', import.meta.url)),
    server: { middlewareMode: true, hmr: false, ws: false },
    optimizeDeps: { noDiscovery: true },
    appType: 'custom',
    logLevel: 'error',
  })
  ;({ useRuntime } = await vite.ssrLoadModule('/src/composables/useRuntime.ts'))
})

after(() => vite.close())

beforeEach(() => {
  storage = new Map()
  writes = 0
  const page = new EventTarget()
  globalThis.window = Object.assign(page, {
    location: { protocol: 'http:', host: 'localhost' },
    setTimeout: (...args) => setTimeout(...args),
    clearTimeout: (...args) => clearTimeout(...args),
    localStorage: {
      getItem: (key) => storage.get(key) ?? null,
      setItem: (key, value) => {
        writes += 1
        storage.set(key, value)
      },
      removeItem: (key) => storage.delete(key),
    },
  })
  globalThis.WebSocket = FakeWebSocket
})

function startRuntime(t) {
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'] })
  const runtime = useRuntime({ boot: ref(null), refreshMemory: async () => {}, showToast: () => {} })
  runtime.connectSocket()
  let seq = 0
  const receive = async (event) => {
    seq += 1
    const message = Object.assign(new Event('message'), { data: JSON.stringify({ seq, turn_id: 'turn_1', ...event }) })
    FakeWebSocket.last.dispatchEvent(message)
    await nextTick()
  }
  return { runtime, receive }
}

function saved() {
  const raw = storage.get(STORAGE_KEY)
  return raw ? JSON.parse(raw) : null
}

test('streaming a long reply saves about once per second, not once per token', async (t) => {
  const { receive } = startRuntime(t)

  for (let i = 0; i < 100; i += 1) {
    await receive({ event: 'message_delta', delta: 'x' })
    t.mock.timers.tick(25)
  }

  assert.ok(writes >= 1 && writes <= 3, `expected 1-3 writes during 2.5s of streaming, got ${writes}`)
})

test('the last streamed tokens are saved after streaming goes quiet', async (t) => {
  const { receive } = startRuntime(t)

  await receive({ event: 'message_delta', delta: 'hello ' })
  await receive({ event: 'message_delta', delta: 'world' })
  t.mock.timers.tick(1000)

  assert.equal(saved().messages[0].content, 'hello world')
  assert.equal(saved().lastSeq, 2)
})

test('a finished reply is saved immediately', async (t) => {
  const { runtime, receive } = startRuntime(t)
  runtime.sendMessage('question')
  await receive({ event: 'message_delta', delta: 'partial' })

  await receive({ event: 'assistant_done', content: 'final answer' })

  assert.equal(saved().messages[1].content, 'final answer')
  assert.equal(saved().currentAssistantId, null)
})

test('leaving the page saves tokens that were still waiting', async (t) => {
  const { receive } = startRuntime(t)
  await receive({ event: 'message_delta', delta: 'unsaved' })

  window.dispatchEvent(new Event('pagehide'))

  assert.equal(saved().messages[0].content, 'unsaved')
})

test('clearing the chat is not undone by a pending save', async (t) => {
  const { runtime, receive } = startRuntime(t)
  await receive({ event: 'message_delta', delta: 'old' })

  runtime.clearChat()
  await nextTick()
  t.mock.timers.tick(5000)

  assert.equal(saved(), null)
})

test('local command output is saved although it has no server event', async (t) => {
  const { runtime } = startRuntime(t)

  runtime.addLocalCommand('/help', 'help text')
  await nextTick()
  t.mock.timers.tick(1000)

  assert.equal(saved().messages[1].content, 'help text')
})
