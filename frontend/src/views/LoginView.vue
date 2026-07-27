<template>
  <div class="page">
    <div class="card">
      <div class="logo">
        <div class="logo-icon">📄</div>
        <span class="logo-text">DocuSense</span>
      </div>
      <p class="tagline">Chat with your documents</p>

      <form @submit.prevent="handleSubmit">
        <div class="field">
          <label>Email</label>
          <input v-model="email" type="email" placeholder="you@example.com" required />
        </div>
        <div class="field">
          <label>Password</label>
          <input v-model="password" type="password" placeholder="••••••••" required />
        </div>
        <button type="submit" class="btn-primary" :disabled="loading">
          {{ loading ? '...' : (isLogin ? 'Sign in' : 'Create account') }}
        </button>
      </form>

      <p class="toggle" @click="isLogin = !isLogin; error = ''">
        {{ isLogin ? "Don't have an account? Register →" : "Already have an account? Sign in →" }}
      </p>

      <p v-if="error" class="error">{{ error }}</p>
    </div>
  </div>
</template>

<script>
export default {
  data() {
    return {
      email: '',
      password: '',
      isLogin: true,
      error: '',
      loading: false
    }
  },
  methods: {
    async handleSubmit() {
      this.loading = true
      this.error = ''
      const endpoint = this.isLogin ? '/auth/login' : '/auth/register'
      try {
        const res = await fetch(`${import.meta.env.VITE_API_URL}${endpoint}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email: this.email, password: this.password })
        })
        const data = await res.json()
        if (data.token) {
          localStorage.setItem('token', data.token)
          this.$router.push('/dashboard')
        } else {
          this.error = data.error || data.message || 'Something went wrong'
        }
      } catch {
        this.error = 'Unable to connect. Please try again.'
      } finally {
        this.loading = false
      }
    }
  }
}
</script>

<style scoped>
.page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(-45deg, #1a1f36, #2d3561, #1e3a5f, #1a2a4a);
  background-size: 400% 400%;
  animation: gradientShift 14s ease infinite;
  padding: 24px;
}

@keyframes gradientShift {
  0%   { background-position: 0% 50%; }
  50%  { background-position: 100% 50%; }
  100% { background-position: 0% 50%; }
}

.card {
  background: #ffffff;
  border-radius: 20px;
  padding: 44px 40px;
  width: 100%;
  max-width: 400px;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.35);
}

.logo {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 6px;
}

.logo-icon { font-size: 30px; line-height: 1; }

.logo-text {
  font-size: 22px;
  font-weight: 700;
  color: #1C2333;
  letter-spacing: -0.4px;
}

.tagline {
  color: #8892B0;
  font-size: 14px;
  margin-bottom: 32px;
}

.field { margin-bottom: 18px; }

.field label {
  display: block;
  font-size: 13px;
  font-weight: 500;
  color: #374151;
  margin-bottom: 6px;
}

.field input {
  width: 100%;
  padding: 10px 14px;
  border: 1.5px solid #E2E5EF;
  border-radius: 10px;
  font-size: 14px;
  color: #1C2333;
  background: #FAFBFC;
  outline: none;
  font-family: inherit;
  transition: border-color 0.15s, box-shadow 0.15s;
}

.field input:focus {
  border-color: #4B6BFB;
  background: #fff;
  box-shadow: 0 0 0 3px rgba(75, 107, 251, 0.12);
}

.btn-primary {
  width: 100%;
  padding: 12px;
  background: #4B6BFB;
  color: #fff;
  border: none;
  border-radius: 10px;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  margin-top: 4px;
  font-family: inherit;
  transition: background 0.15s, transform 0.1s;
}

.btn-primary:hover:not(:disabled) { background: #3A58EA; }
.btn-primary:active:not(:disabled) { transform: scale(0.99); }
.btn-primary:disabled { background: #A0B1FA; cursor: not-allowed; }

.toggle {
  text-align: center;
  margin-top: 22px;
  font-size: 13px;
  color: #4B6BFB;
  cursor: pointer;
  transition: opacity 0.15s;
}
.toggle:hover { opacity: 0.75; }

.error {
  margin-top: 16px;
  padding: 10px 14px;
  background: #FEF2F2;
  border: 1px solid #FECACA;
  border-radius: 8px;
  color: #DC2626;
  font-size: 13px;
  text-align: center;
}
</style>