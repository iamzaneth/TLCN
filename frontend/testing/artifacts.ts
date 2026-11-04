import { writeFile } from 'node:fs/promises'
import { test, type Page } from '@playwright/test'

// Routine runs retain only failures. Capture successful visual reviews explicitly.
export const captureArtifacts = process.env.TLCN_CAPTURE_ARTIFACTS === '1'

export async function captureScreenshot(page: Page, name: string, fullPage = false) {
  if (captureArtifacts) await page.screenshot({ path: test.info().outputPath(name), fullPage })
}

export async function attachReport(name: string, body: string) {
  if (!captureArtifacts) return
  await writeFile(test.info().outputPath(name), body)
  await test.info().attach(name, { body, contentType: 'application/json' })
}
