import { defineConfig } from '@playwright/test'
import { captureArtifacts } from './testing/artifacts'
export default defineConfig({
  outputDir: './test-results/e2e', reporter: 'list',
  preserveOutput: captureArtifacts ? 'always' : 'failures-only',
  testDir: './e2e', fullyParallel: false, workers: 1, timeout: 30_000,
  use: { screenshot: 'only-on-failure', trace: 'retain-on-failure', video: 'off', baseURL: 'http://127.0.0.1:5178', channel: 'chrome', headless: true, viewport: { width: 1440, height: 1000 } },
  webServer: {
    command: 'npm run dev -- --host 127.0.0.1 --port 5178 --strictPort',
    url: 'http://127.0.0.1:5178', reuseExistingServer: false,
    // Synthetic transport only in this test server; no production project/key or writes.
    env: { VITE_LIVE_REALTIME_TRANSPORT: 'direct', VITE_SUPABASE_URL: 'http://127.0.0.1:54321', VITE_SUPABASE_PUBLISHABLE_KEY: 'sb_publishable_local_browser_test' },
  },
})
