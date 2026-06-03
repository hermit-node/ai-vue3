import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

function listEnv(value) {
  return (value || '')
    .split(',')
    .map(item => item.trim())
    .filter(Boolean)
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const apiTarget = env.VITE_API_TARGET || 'http://127.0.0.1:5050'
  const allowedHosts = listEnv(env.VITE_ALLOWED_HOSTS)

  return {
    plugins: [vue()],
    server: {
      host: '0.0.0.0',
      port: 5173,
      strictPort: true,
      ...(allowedHosts.length ? { allowedHosts } : {}),
      proxy: {
        '/api': {
          target: apiTarget,
          changeOrigin: true,
        },
      },
    },
    preview: {
      host: '0.0.0.0',
      port: 4173,
      strictPort: true,
      ...(allowedHosts.length ? { allowedHosts } : {}),
    },
  }
})
