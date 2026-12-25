import { defineConfig } from '@playwright/test'

const api = 'http://127.0.0.1:18080'
const baseURL = 'http://127.0.0.1:15173'

export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  expect: { timeout: 10_000 },
  use: {
    baseURL,
    channel: process.env.PLAYWRIGHT_CHANNEL || undefined,
    screenshot: 'only-on-failure',
  },
  webServer: [
    {
      command: 'cd ../backend && uv run python ../frontend/e2e/server.py',
      url: api + '/api/health',
      gracefulShutdown: { signal: 'SIGTERM', timeout: 5000 },
    },
    {
      command: 'npm run dev -- --host 127.0.0.1 --port 15173 --strictPort',
      env: { VITE_PROXY_TARGET: api, VITE_API_BASE_URL: '' },
      url: baseURL,
    },
  ],
})
