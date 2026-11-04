import { defineConfig } from '@playwright/test'
import { captureArtifacts } from './testing/artifacts'
export default defineConfig({
  outputDir: './test-results/operational', reporter: 'list',
  preserveOutput: captureArtifacts ? 'always' : 'failures-only',
  testDir: './operational', fullyParallel: false, workers: 1, timeout: 120_000,
  expect: { timeout: 45_000 },
  use: { screenshot: 'only-on-failure', trace: 'retain-on-failure', video: 'off', channel: 'chrome', headless: true, viewport: { width: 1440, height: 1000 } },
})
