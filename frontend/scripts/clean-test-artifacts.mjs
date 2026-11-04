import { rmSync } from 'node:fs'

// Deliberately limited to Playwright output, never runtime caches or backups.
for (const directory of ['test-results', 'playwright-report']) {
  rmSync(new URL(`../${directory}/`, import.meta.url), { recursive: true, force: true })
}
console.log('Đã dọn artifact Playwright.')
