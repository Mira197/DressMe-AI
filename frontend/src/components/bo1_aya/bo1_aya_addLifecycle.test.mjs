import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const scanner = readFileSync(new URL('./bo1_aya_SmartClosetScanner.tsx', import.meta.url), 'utf8')
const page = readFileSync(new URL('../../pages/bo1_aya_WardrobePage.tsx', import.meta.url), 'utf8')

test('terminal saved view is separate from review deadlines and controls', () => {
  const start = scanner.indexOf('if (["added", "already_added"].includes(entry.status) && entry.savedItem)')
  const end = scanner.indexOf('const expired = isExpired(entry)', start)
  const saved = scanner.slice(start, end)
  assert(start > 0 && end > start)
  for (const label of ['Welcome Back to Your Wardrobe!', 'This Piece Is Already in Your Closet', 'Add Another Item']) assert(saved.includes(label))
  for (const label of ['expires_at', 'Add Reviewed Items', 'role="alert"']) assert(!saved.includes(label))
  assert(scanner.includes('!postAddContent && !settled && <footer'))
  assert(saved.includes('entries.length > 1'))
})

test('conflict presentation requires successful owner-scoped detail lookup', () => {
  assert(scanner.includes('savedItem = await bo1AyaWardrobeApi.getGarment(existingGarmentId)'))
  assert(scanner.includes('catch { existingGarmentId = undefined }'))
  assert(scanner.includes('saved.addition_outcome === "existing" ? "already_added" : "added"'))
})

test('view action verifies list visibility and refreshes before closing and opening item', () => {
  const start = page.indexOf('onViewSaved={async id =>')
  const block = page.slice(start, page.indexOf('onAdded={refreshWardrobe}', start))
  for (const label of ['getGarment(id)', 'listGarments()', 'active.some', 'await refreshWardrobe()', 'setViewMode("classic")', 'setDetail(view(current))', 'setScannerOpen(false)']) assert(block.includes(label))
  assert(block.indexOf('active.some') < block.indexOf('setScannerOpen(false)'))
})
