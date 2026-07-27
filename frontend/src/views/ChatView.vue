<template>
  <div class="chat-layout">

    <!-- Header -->
    <header class="chat-header">
      <button class="btn-back" @click="router.push('/dashboard')">
        ← Back
      </button>
      <div class="header-center">
        <span class="doc-icon">{{ fileIcon(docName) }}</span>
        <span class="doc-title">{{ docName || 'Loading…' }}</span>
      </div>
      <button class="btn-clear" @click="clearHistory" :disabled="!messages.length">
        Clear history
      </button>
    </header>

    <!-- Messages -->
    <div class="messages" ref="messagesEl">
      <div v-if="loadingHistory" class="status-msg">Loading conversation…</div>

      <div v-if="!loadingHistory && !messages.length" class="empty-chat">
        <p class="empty-icon">💬</p>
        <p class="empty-text">Ask anything about this document</p>
      </div>

      <template v-for="(msg, idx) in messages" :key="idx">
        <div :class="['msg', msg.role]">
          <div class="bubble">
            {{ msg.content }}<span v-if="msg.streaming" class="cursor">▋</span>
          </div>

          <div v-if="msg.role === 'assistant' && msg.sources?.length" class="sources-wrap">
            <button class="sources-toggle" @click="toggleSources(idx)">
              {{ openSources[idx] ? '▾' : '▸' }}
              {{ msg.sources.length }} source{{ msg.sources.length !== 1 ? 's' : '' }}
            </button>
            <transition name="slide">
              <div v-if="openSources[idx]" class="sources-list">
                <div v-for="(src, si) in msg.sources" :key="si" class="source-item">
                  <span v-if="src.page" class="page-badge">
                    p.{{ src.page }}<template v-if="src.line_start"> · L{{ src.line_start }}–{{ src.line_end }}</template>
                  </span>
                  <span v-else class="page-badge muted">chunk {{ src.chunk_index }}</span>
                  <p class="source-preview">{{ src.preview }}</p>
                </div>
              </div>
            </transition>
          </div>
        </div>
      </template>

      <div v-if="errorMsg" class="error-msg">{{ errorMsg }}</div>
    </div>

    <!-- Input -->
    <div class="input-bar">
      <textarea
        v-model="inputText"
        @keydown.enter.exact.prevent="sendQuery"
        :disabled="streaming"
        placeholder="Ask something… (Enter to send, Shift+Enter for newline)"
        rows="1"
        ref="textarea"
        @input="autoResize"
      />
      <button class="btn-send" @click="sendQuery" :disabled="streaming || !inputText.trim()">
        {{ streaming ? '…' : 'Send' }}
      </button>
    </div>

  </div>
</template>

<script setup>
import { ref, reactive, onMounted, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'

const route  = useRoute()
const router = useRouter()
const docId  = route.params.id

const apiUrl = import.meta.env.VITE_API_URL
const token  = () => localStorage.getItem('token')

const messages       = ref([])
const openSources    = reactive({})
const inputText      = ref('')
const streaming      = ref(false)
const loadingHistory = ref(true)
const errorMsg       = ref('')
const docName        = ref('')
const messagesEl     = ref(null)
const textarea       = ref(null)

function authHeaders() {
  return { Authorization: `Bearer ${token()}`, 'Content-Type': 'application/json' }
}

function scrollToBottom() {
  nextTick(() => {
    if (messagesEl.value) messagesEl.value.scrollTop = messagesEl.value.scrollHeight
  })
}

function toggleSources(idx) {
  openSources[idx] = !openSources[idx]
}

function autoResize() {
  const el = textarea.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = Math.min(el.scrollHeight, 140) + 'px'
}

function fileIcon(filename) {
  if (!filename) return '📄'
  const ext = filename.split('.').pop().toLowerCase()
  const icons = { pdf: '📄', txt: '📝', md: '📝', png: '🖼️', jpg: '🖼️', jpeg: '🖼️', tiff: '🖼️', bmp: '🖼️', webp: '🖼️' }
  return icons[ext] ?? '📁'
}

async function loadHistory() {
  try {
    const res = await fetch(`${apiUrl}/documents/${docId}/messages`, { headers: authHeaders() })
    if (res.status === 401) { router.push('/'); return }
    if (!res.ok) throw new Error('Failed to load history')
    const data = await res.json()
    docName.value  = data.document_name
    messages.value = data.messages
    scrollToBottom()
  } catch (e) {
    errorMsg.value = e.message
  } finally {
    loadingHistory.value = false
  }
}

async function sendQuery() {
  const text = inputText.value.trim()
  if (!text || streaming.value) return

  inputText.value = ''
  errorMsg.value  = ''
  if (textarea.value) textarea.value.style.height = 'auto'

  messages.value.push({ role: 'user', content: text, sources: [] })
  const aIdx = messages.value.length
  messages.value.push({ role: 'assistant', content: '', sources: [], streaming: true })
  scrollToBottom()

  streaming.value = true

  try {
    const res = await fetch(`${apiUrl}/documents/${docId}/query`, {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({ query: text }),
    })

    if (res.status === 401) { router.push('/'); return }
    if (!res.ok) {
      const err = await res.json().catch(() => ({}))
      throw new Error(err.error || `HTTP ${res.status}`)
    }

    const reader  = res.body.getReader()
    const decoder = new TextDecoder()
    let   buffer  = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop()

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue
        let evt
        try { evt = JSON.parse(line.slice(6)) } catch { continue }

        if (evt.type === 'token') {
          messages.value[aIdx].content += evt.content
          scrollToBottom()
        } else if (evt.type === 'done') {
          messages.value[aIdx].sources   = evt.sources || []
          messages.value[aIdx].streaming = false
        } else if (evt.type === 'error') {
          throw new Error(evt.message)
        }
      }
    }

  } catch (e) {
    errorMsg.value = e.message
    if (messages.value[aIdx] && !messages.value[aIdx].content) {
      messages.value.splice(aIdx, 1)
    } else if (messages.value[aIdx]) {
      messages.value[aIdx].streaming = false
    }
  } finally {
    streaming.value = false
    scrollToBottom()
  }
}

async function clearHistory() {
  if (!confirm('Clear all conversation history for this document?')) return
  try {
    await fetch(`${apiUrl}/documents/${docId}/messages`, {
      method: 'DELETE', headers: authHeaders(),
    })
    messages.value = []
    Object.keys(openSources).forEach(k => delete openSources[k])
  } catch {
    errorMsg.value = 'Failed to clear history.'
  }
}

onMounted(loadHistory)
</script>

<style scoped>
.chat-layout {
  display: flex;
  flex-direction: column;
  height: 100vh;
  background: #F5F6FA;
}

/* ── Header ──────────────────────────────── */
.chat-header {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 0 20px;
  height: 56px;
  background: #1C2333;
  border-bottom: 1px solid #2A3147;
  flex-shrink: 0;
  position: sticky;
  top: 0;
  z-index: 10;
}

.btn-back {
  background: none;
  border: 1px solid #2A3147;
  border-radius: 7px;
  padding: 6px 12px;
  color: #8892B0;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  font-family: inherit;
  white-space: nowrap;
  transition: color 0.15s, border-color 0.15s;
}
.btn-back:hover { color: #fff; border-color: #4B6BFB; }

.header-center {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 8px;
  overflow: hidden;
}

.doc-icon { font-size: 18px; flex-shrink: 0; }

.doc-title {
  font-size: 14px;
  font-weight: 600;
  color: #E8EAF6;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.btn-clear {
  background: none;
  border: 1px solid #2A3147;
  border-radius: 7px;
  padding: 6px 12px;
  color: #8892B0;
  font-size: 13px;
  cursor: pointer;
  font-family: inherit;
  white-space: nowrap;
  transition: color 0.15s, border-color 0.15s;
}
.btn-clear:hover:not(:disabled) { color: #EF4444; border-color: #EF4444; }
.btn-clear:disabled { opacity: 0.4; cursor: not-allowed; }

/* ── Messages ────────────────────────────── */
.messages {
  flex: 1;
  overflow-y: auto;
  padding: 24px 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  max-width: 860px;
  width: 100%;
  margin: 0 auto;
  align-self: stretch;
}

.status-msg {
  color: #8892B0;
  text-align: center;
  padding: 40px;
  font-size: 14px;
}

.empty-chat {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 60px;
}
.empty-icon { font-size: 36px; }
.empty-text { font-size: 16px; font-weight: 600; color: #6B7896; }

.error-msg {
  color: #DC2626;
  background: #FEF2F2;
  border: 1px solid #FECACA;
  border-radius: 10px;
  padding: 12px 16px;
  font-size: 14px;
}

/* ── Message bubbles ─────────────────────── */
.msg {
  display: flex;
  flex-direction: column;
  max-width: 76%;
}
.msg.user      { align-self: flex-end; align-items: flex-end; }
.msg.assistant { align-self: flex-start; align-items: flex-start; }

.bubble {
  padding: 12px 16px;
  border-radius: 16px;
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.6;
  font-size: 14.5px;
}

.msg.user .bubble {
  background: #4B6BFB;
  color: #fff;
  border-bottom-right-radius: 4px;
}

.msg.assistant .bubble {
  background: #ffffff;
  color: #1C2333;
  border-bottom-left-radius: 4px;
  border: 1px solid #E2E5EF;
  box-shadow: 0 1px 3px rgba(0,0,0,0.05);
}

.cursor {
  display: inline-block;
  animation: blink 0.8s step-end infinite;
  color: #4B6BFB;
}
@keyframes blink { 50% { opacity: 0 } }

/* ── Sources ─────────────────────────────── */
.sources-wrap { margin-top: 6px; }

.sources-toggle {
  background: none;
  border: none;
  color: #8892B0;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  padding: 2px 0;
  font-family: inherit;
  transition: color 0.15s;
}
.sources-toggle:hover { color: #4B6BFB; }

.sources-list {
  margin-top: 6px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.source-item {
  background: #fff;
  border: 1px solid #E2E5EF;
  border-radius: 10px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.page-badge {
  font-size: 11px;
  font-weight: 600;
  background: #EEF1FF;
  color: #4B6BFB;
  border-radius: 5px;
  padding: 2px 7px;
  align-self: flex-start;
}
.page-badge.muted { background: #F1F5F9; color: #6B7896; }

.source-preview {
  margin: 0;
  font-size: 12.5px;
  color: #6B7896;
  line-height: 1.5;
}

.slide-enter-active, .slide-leave-active { transition: all 0.15s ease; }
.slide-enter-from, .slide-leave-to { opacity: 0; transform: translateY(-4px); }

/* ── Input bar ───────────────────────────── */
.input-bar {
  display: flex;
  gap: 10px;
  padding: 14px 20px;
  background: #fff;
  border-top: 1px solid #E2E5EF;
  max-width: 860px;
  width: 100%;
  margin: 0 auto;
  align-self: stretch;
}

.input-bar textarea {
  flex: 1;
  resize: none;
  border: 1.5px solid #E2E5EF;
  border-radius: 12px;
  padding: 10px 14px;
  font-size: 14px;
  color: #1C2333;
  font-family: inherit;
  outline: none;
  line-height: 1.5;
  min-height: 44px;
  max-height: 140px;
  overflow-y: auto;
  transition: border-color 0.15s, box-shadow 0.15s;
}
.input-bar textarea:focus {
  border-color: #4B6BFB;
  box-shadow: 0 0 0 3px rgba(75, 107, 251, 0.1);
}
.input-bar textarea:disabled { background: #F9FAFB; }

.btn-send {
  padding: 10px 20px;
  background: #4B6BFB;
  color: #fff;
  border: none;
  border-radius: 12px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  font-family: inherit;
  white-space: nowrap;
  align-self: flex-end;
  transition: background 0.15s;
  min-width: 72px;
}
.btn-send:hover:not(:disabled) { background: #3A58EA; }
.btn-send:disabled { background: #A0B1FA; cursor: not-allowed; }
</style>