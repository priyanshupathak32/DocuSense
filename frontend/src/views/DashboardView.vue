<template>
  <div class="layout">

    <!-- Navbar -->
    <nav class="navbar">
      <div class="nav-inner">
        <div class="nav-logo">
          <span class="nav-logo-icon">📄</span>
          <span class="nav-logo-text">DocuSense</span>
        </div>
        <button class="btn-logout" @click="logout">Sign out</button>
      </div>
    </nav>

    <!-- Main content -->
    <main class="main">
      <div class="container">

        <!-- Header -->
        <div class="section-header">
          <h1 class="section-title">My Documents</h1>
          <span class="doc-count" v-if="documents.length">{{ documents.length }} file{{ documents.length !== 1 ? 's' : '' }}</span>
        </div>

        <!-- Upload zone -->
        <div
          class="upload-zone"
          :class="{ dragging: isDragging, uploading: uploading }"
          @click="!uploading && $refs.fileInput.click()"
          @dragover.prevent="isDragging = true"
          @dragleave.prevent="isDragging = false"
          @drop.prevent="handleDrop"
        >
          <input type="file" ref="fileInput" @change="handleUpload" style="display:none" />

          <template v-if="!uploading">
            <div class="upload-icon-wrap">⬆</div>
            <p class="upload-label">Click to upload or drag a file here</p>
            <p class="upload-hint">PDF · PNG · JPG · TXT · MD — up to 100 MB</p>
          </template>

          <template v-else>
            <div class="upload-icon-wrap spin">⟳</div>
            <p class="upload-label">Uploading… {{ uploadProgress }}%</p>
            <progress :value="uploadProgress" max="100" class="upload-bar"></progress>
          </template>
        </div>

        <p v-if="message" class="upload-message">{{ message }}</p>

        <!-- Empty state -->
        <div v-if="!documents.length && !uploading" class="empty-state">
          <p class="empty-icon">📂</p>
          <p class="empty-text">No documents yet</p>
          <p class="empty-sub">Upload a file above to get started</p>
        </div>

        <!-- Document grid -->
        <div class="doc-grid" v-if="documents.length">
          <div
            v-for="doc in documents"
            :key="doc.id"
            class="doc-card"
            :class="{ clickable: doc.status === 'ready' }"
            @click="doc.status === 'ready' && goToChat(doc.id)"
          >
            <div class="card-icon">{{ fileIcon(doc.filename) }}</div>

            <div class="card-body">
              <p class="card-name" :title="doc.filename">{{ doc.filename }}</p>
              <p class="card-date">{{ formatDate(doc.uploaded_at) }}</p>
            </div>

            <div class="card-footer">
              <!-- Status -->
              <span v-if="doc.status === 'ready'" class="badge badge-ready">● Ready</span>
              <span v-else-if="doc.status === 'pending'" class="badge badge-pending">
                ◌ Queued <progress class="inline-progress"></progress>
              </span>
              <span v-else-if="doc.status === 'processing'" class="badge badge-processing">
                ◌ Processing <progress class="inline-progress"></progress>
              </span>
              <span v-else-if="doc.status === 'failed'" class="badge badge-failed">✕ Failed</span>

              <!-- Actions -->
              <div class="card-actions">
                <button
                  v-if="doc.status === 'failed'"
                  class="btn-retry"
                  @click.stop="retryDocument(doc.id)"
                  title="Retry"
                >↺ Retry</button>
                <button
                  class="btn-delete"
                  @click.stop="deleteDocument(doc.id)"
                  title="Delete"
                >✕</button>
              </div>
            </div>
          </div>
        </div>

      </div>
    </main>
  </div>
</template>

<script>
const API = import.meta.env.VITE_API_URL

export default {
  data() {
    return {
      documents: [],
      message: '',
      uploadProgress: 0,
      uploading: false,
      isDragging: false
    }
  },
  mounted() {
    this.fetchDocuments()
    this.startPolling()
  },
  methods: {
    logout() {
      localStorage.removeItem('token')
      this.$router.push('/')
    },
    handleUnauthorized(res) {
      if (res.status === 401) {
        localStorage.removeItem('token')
        this.$router.push('/')
        return true
      }
      return false
    },
    async fetchDocuments() {
      const res = await fetch(`${API}/documents/`, {
        headers: { Authorization: `Bearer ${localStorage.getItem('token')}` }
      })
      if (this.handleUnauthorized(res)) return
      const data = await res.json()
      this.documents = data.documents || []
    },
    startPolling() {
      setInterval(async () => {
        await this.fetchDocuments()
      }, 3000)
    },
    handleDrop(event) {
      this.isDragging = false
      const file = event.dataTransfer.files[0]
      if (!file) return
      this.handleUpload({ target: { files: [file] } })
    },
    async handleUpload(event) {
      const file = event.target.files[0]
      if (!file) return

      const formData = new FormData()
      formData.append('file', file)

      this.uploading = true
      this.uploadProgress = 0
      this.message = ''

      const uploadPromise = new Promise((resolve, reject) => {
        const xhr = new XMLHttpRequest()
        xhr.addEventListener('load', () => resolve(xhr))
        xhr.addEventListener('error', reject)
        xhr.open('POST', `${API}/documents/upload`)
        xhr.setRequestHeader('Authorization', `Bearer ${localStorage.getItem('token')}`)
        xhr.send(formData)
      })

      const animatePromise = new Promise(resolve => {
        const timer = setInterval(() => {
          this.uploadProgress += 5
          if (this.uploadProgress >= 100) {
            this.uploadProgress = 100
            clearInterval(timer)
            resolve()
          }
        }, 75)
      })

      let xhr
      try {
        [xhr] = await Promise.all([uploadPromise, animatePromise])
      } catch {
        this.uploading = false
        this.message = 'Upload failed. Please try again.'
        return
      }

      if (xhr.status === 401) {
        this.uploading = false
        localStorage.removeItem('token')
        this.$router.push('/')
        return
      }
      if (xhr.status === 429) {
        this.uploading = false
        this.message = 'Upload limit reached. Try again later.'
        return
      }
      if (xhr.status !== 201) {
        this.uploading = false
        try {
          const err = JSON.parse(xhr.responseText)
          this.message = err.error || 'Upload failed.'
        } catch {
          this.message = 'Upload failed.'
        }
        return
      }

      const data = JSON.parse(xhr.responseText)
      this.message = `File uploaded — processing will begin shortly.`
      await this.fetchDocuments()
      this.uploading = false

      // Reset the file input
      if (this.$refs.fileInput) this.$refs.fileInput.value = ''
    },
    async retryDocument(id) {
      const res = await fetch(`${API}/documents/${id}/retry`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${localStorage.getItem('token')}` }
      })
      if (this.handleUnauthorized(res)) return
      await this.fetchDocuments()
    },
    async deleteDocument(id) {
      const res = await fetch(`${API}/documents/${id}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${localStorage.getItem('token')}` }
      })
      if (this.handleUnauthorized(res)) return
      this.documents = this.documents.filter(doc => doc.id !== id)
    },
    goToChat(id) {
      this.$router.push(`/chat/${id}`)
    },
    fileIcon(filename) {
      const ext = filename.split('.').pop().toLowerCase()
      const icons = {
        pdf: '📄', txt: '📝', md: '📝',
        png: '🖼️', jpg: '🖼️', jpeg: '🖼️',
        tiff: '🖼️', bmp: '🖼️', webp: '🖼️',
      }
      return icons[ext] ?? '📁'
    },
    formatDate(iso) {
      return new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
    }
  }
}
</script>

<style scoped>
.layout {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: #F5F6FA;
}

/* ── Navbar ──────────────────────────────── */
.navbar {
  background: #1C2333;
  border-bottom: 1px solid #2A3147;
  position: sticky;
  top: 0;
  z-index: 100;
}

.nav-inner {
  max-width: 1100px;
  margin: 0 auto;
  padding: 0 24px;
  height: 56px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.nav-logo {
  display: flex;
  align-items: center;
  gap: 8px;
}

.nav-logo-icon { font-size: 22px; }

.nav-logo-text {
  font-size: 17px;
  font-weight: 700;
  color: #FFFFFF;
  letter-spacing: -0.3px;
}

.btn-logout {
  font-size: 13px;
  font-weight: 500;
  color: #8892B0;
  background: none;
  border: 1px solid #2A3147;
  border-radius: 7px;
  padding: 6px 14px;
  cursor: pointer;
  font-family: inherit;
  transition: color 0.15s, border-color 0.15s;
}
.btn-logout:hover { color: #fff; border-color: #4B6BFB; }

/* ── Main ────────────────────────────────── */
.main { flex: 1; padding: 36px 24px 60px; }

.container { max-width: 1100px; margin: 0 auto; }

.section-header {
  display: flex;
  align-items: baseline;
  gap: 12px;
  margin-bottom: 24px;
}

.section-title {
  font-size: 24px;
  font-weight: 700;
  color: #1C2333;
  letter-spacing: -0.4px;
}

.doc-count {
  font-size: 13px;
  color: #8892B0;
  font-weight: 500;
}

/* ── Upload zone ─────────────────────────── */
.upload-zone {
  border: 2px dashed #D1D5E0;
  border-radius: 14px;
  padding: 36px 24px;
  text-align: center;
  cursor: pointer;
  background: #fff;
  margin-bottom: 12px;
  transition: border-color 0.15s, background 0.15s;
}
.upload-zone:hover { border-color: #4B6BFB; background: #FAFBFF; }
.upload-zone.dragging { border-color: #4B6BFB; background: #EEF1FF; }
.upload-zone.uploading { cursor: default; border-color: #A0B1FA; }

.upload-icon-wrap {
  font-size: 28px;
  margin-bottom: 10px;
  color: #4B6BFB;
}

.upload-icon-wrap.spin {
  display: inline-block;
  animation: spin 1s linear infinite;
}

@keyframes spin { to { transform: rotate(360deg); } }

.upload-label {
  font-size: 15px;
  font-weight: 600;
  color: #1C2333;
  margin-bottom: 4px;
}

.upload-hint {
  font-size: 13px;
  color: #8892B0;
}

.upload-bar {
  width: 100%;
  max-width: 280px;
  height: 6px;
  margin-top: 12px;
  border-radius: 3px;
  overflow: hidden;
}

.upload-message {
  font-size: 13px;
  color: #4B6BFB;
  margin-bottom: 24px;
  padding: 10px 14px;
  background: #EEF1FF;
  border-radius: 8px;
}

/* ── Empty state ─────────────────────────── */
.empty-state {
  text-align: center;
  padding: 60px 24px;
}
.empty-icon { font-size: 40px; margin-bottom: 12px; }
.empty-text { font-size: 16px; font-weight: 600; color: #374151; margin-bottom: 6px; }
.empty-sub  { font-size: 14px; color: #8892B0; }

/* ── Document grid ───────────────────────── */
.doc-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
  gap: 16px;
  margin-top: 24px;
}

.doc-card {
  background: #fff;
  border: 1.5px solid #E2E5EF;
  border-radius: 14px;
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  transition: box-shadow 0.15s, border-color 0.15s, transform 0.1s;
}

.doc-card.clickable { cursor: pointer; }
.doc-card.clickable:hover {
  box-shadow: 0 4px 20px rgba(0,0,0,0.08);
  border-color: #4B6BFB;
  transform: translateY(-1px);
}

.card-icon { font-size: 36px; line-height: 1; }

.card-body { flex: 1; min-width: 0; }

.card-name {
  font-size: 14px;
  font-weight: 600;
  color: #1C2333;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin-bottom: 4px;
}

.card-date { font-size: 12px; color: #8892B0; }

.card-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

/* Status badges */
.badge {
  font-size: 12px;
  font-weight: 500;
  border-radius: 6px;
  padding: 3px 8px;
  display: flex;
  align-items: center;
  gap: 5px;
}

.badge-ready      { background: #DCFCE7; color: #166534; }
.badge-pending    { background: #FEF9C3; color: #854D0E; }
.badge-processing { background: #EDE9FE; color: #5B21B6; }
.badge-failed     { background: #FEE2E2; color: #991B1B; }

.inline-progress {
  width: 40px;
  height: 4px;
}

/* Action buttons */
.card-actions { display: flex; gap: 6px; align-items: center; }

.btn-delete {
  width: 28px;
  height: 28px;
  border-radius: 7px;
  border: 1px solid #FECACA;
  background: none;
  color: #DC2626;
  font-size: 12px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.15s;
}
.btn-delete:hover { background: #FEE2E2; }

.btn-retry {
  font-size: 12px;
  font-weight: 500;
  padding: 4px 10px;
  border-radius: 7px;
  border: 1px solid #A0B1FA;
  background: none;
  color: #4B6BFB;
  cursor: pointer;
  font-family: inherit;
  transition: background 0.15s;
}
.btn-retry:hover { background: #EEF1FF; }
</style>