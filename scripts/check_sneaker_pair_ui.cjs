const { chromium } = require(process.env.DRESSME_PLAYWRIGHT || 'playwright')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')

async function main() {
  const analysis = JSON.parse(fs.readFileSync(path.resolve(__dirname, '../../work/sneaker-pair-analysis.json'), 'utf8'))
  const browser = await chromium.launch({ channel: 'msedge', headless: true })
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } })
    page.setDefaultTimeout(30000)
    await page.route('**/api/discovery/analyze-outfit', route => route.fulfill({ json: analysis }))
    await page.goto('http://127.0.0.1:8443/discover')
    await page.getByLabel('Upload inspiration', { exact: true }).setInputFiles(path.resolve(__dirname, '../../work/sneaker-pair-reference.png'))
    await page.getByLabel('Piece 1 type', { exact: true }).waitFor()
    assert.equal(await page.locator('.bo5-detected-pieces article').count(), 1)
    await page.getByLabel('Piece 1 color', { exact: true }).selectOption('blue')
    await page.getByLabel('Piece 1 secondary color', { exact: true }).selectOption('white')
    assert.equal(await page.getByLabel('Piece 1 secondary color', { exact: true }).locator('option[value="blue"]').count(), 0)
    await page.locator('.bo5-detected-pieces').screenshot({ path: path.resolve(__dirname, '../../outputs/sneaker-primary-secondary.png') })
    const searched = page.waitForResponse(response => response.url().endsWith('/api/discovery/search-outfit'))
    await page.getByRole('button', { name: 'Search all selected pieces' }).click()
    const result = await (await searched).json()
    assert.equal(result.groups.length, 1)
    assert.equal(result.groups[0].secondary_color, 'white')
    assert(result.groups[0].results.length > 0)
    await page.getByRole('button', { name: 'Choose for outfit', exact: true }).first().click()
    await page.getByRole('button', { name: 'Save complete outfit', exact: true }).click()
    const saved = await page.evaluate(() => JSON.parse(localStorage.getItem('dressme-outfits')))
    assert.equal(saved[0].outfitPieces.length, 1)
    assert.equal(saved[0].outfitPieces[0].secondaryColor, 'white')
    // Manual recovery when automatic grouping was inconclusive.
    const first = analysis.items[0]
    await page.unroute('**/api/discovery/analyze-outfit')
    await page.route('**/api/discovery/analyze-outfit', route => route.fulfill({ json: { items: [
      { ...first, id: 'left', grouped_count: undefined, box: [0, 0, .4, 1] },
      { ...first, id: 'right', grouped_count: undefined, box: [.6, 0, 1, 1] },
    ] } }))
    await page.reload()
    await page.getByLabel('Upload inspiration', { exact: true }).setInputFiles(path.resolve(__dirname, '../../work/sneaker-pair-reference.png'))
    await page.getByRole('button', { name: 'Group selected shoes as one pair' }).click()
    assert.equal(await page.locator('.bo5-detected-pieces article').count(), 1)
    await page.getByLabel('Piece 1 color', { exact: true }).selectOption('white')
    await page.getByLabel('Piece 1 secondary color', { exact: true }).selectOption('blue')
    await page.getByLabel('Piece 1 color', { exact: true }).selectOption('blue')
    assert.equal(await page.getByLabel('Piece 1 secondary color', { exact: true }).inputValue(), '')
    console.log('PASS: one footwear slot, two distinct editable colors, search, saved colors and manual pair grouping.')
  } finally { await browser.close() }
}
main().catch(error => { console.error(error); process.exitCode = 1 })
