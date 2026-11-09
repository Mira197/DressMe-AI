import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import { createElement } from "react"
import { renderToStaticMarkup } from "react-dom/server"
import ts from "typescript"

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')

const urls = new Map()
function moduleUrl(name) {
  if (urls.has(name)) return urls.get(name)
  let compiled = ts.transpileModule(readFileSync(new URL(name, import.meta.url), "utf8"), {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020, jsx: ts.JsxEmit.ReactJSX },
  }).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl).replace(/^import ["'][^"']+\.css["'];?\s*$/gm, "")
  for (const external of ["react/jsx-runtime", "react", "lucide-react", "three"]) {
    compiled = compiled.replaceAll(`from "${external}"`, `from "${import.meta.resolve(external)}"`)
  }
  for (const local of ["bo1_aya_immersivePolicy", "bo1_aya_passportPolicy", "bo1_aya_3DFallback"]) {
    if (compiled.includes(`from "./${local}"`)) compiled = compiled.replace(`from "./${local}"`,
      `from "${moduleUrl(`./${local}.${local.endsWith("Fallback") ? "tsx" : "ts"}`)}"`)
  }
  compiled = compiled.replace('from "../../services/bo1_aya_wardrobeApi"',
    `from "data:text/javascript,export const bo1AyaWardrobeApi={imageUrl:p=>'http://127.0.0.1:8761'+p}"`)
  const url = `data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`
  urls.set(name, url)
  return url
}
const policy = await import(moduleUrl("./bo1_aya_immersivePolicy.ts"))
const id = "61e44353-066b-48c8-b5ef-1a7356230bf7"
const garment = { metadata: { garment_id: id, category: "jacket", color: "black", style: "casual",
  season: "autumn", pattern: "solid", sleeve_length: "long", closure: "zipper", attribute_provenance: {} },
  indexing_status: "indexed", image_url: `/api/bo1-aya/garments/${id}/image`, updated_at: "2026-10-21T08:00:00Z" }
const tick = () => new Promise((resolve) => setImmediate(resolve))

test("WebGL2 detection handles absent, failed, and successful contexts and releases its probe", () => {
  assert.equal(policy.bo1AyaSupportsWebGL2(() => ({ getContext: () => null })), false)
  assert.equal(policy.bo1AyaSupportsWebGL2(() => { throw new Error("unavailable") }), false)
  let released = 0
  assert.equal(policy.bo1AyaSupportsWebGL2(() => ({ getContext: () => ({ getExtension: () => ({ loseContext: () => released++ }) }) })), true)
  assert.equal(released, 1)
})

test("camera commands remain bounded over repeated rotations and zooms", () => {
  let state = { azimuth: 0, distance: policy.BO1_AYA_CAMERA.initialDistance }
  for (const action of ["left", "right", "closer", "farther"]) for (let i = 0; i < 100; i++) {
    state = policy.bo1AyaCameraStep(state.azimuth, state.distance, action)
    assert.ok(state.azimuth >= policy.BO1_AYA_CAMERA.minAzimuth && state.azimuth <= policy.BO1_AYA_CAMERA.maxAzimuth)
    assert.ok(state.distance >= 3.8 && state.distance <= 8)
  }
  assert.deepEqual(policy.bo1AyaCameraStep(NaN, Infinity, "reset"), { azimuth: 0, distance: policy.BO1_AYA_CAMERA.initialDistance })
})

test("resource owner releases an accepted asset exactly once even with repeated cleanup", async () => {
  const asset = {}, accepted = [], disposed = []
  const close = policy.bo1AyaResourceLease(async () => asset, (item) => accepted.push(item), (item) => disposed.push(item), () => assert.fail())
  await tick()
  assert.deepEqual(accepted, [asset])
  close(); close()
  assert.deepEqual(disposed, [asset])
})

test("late image completion after unmount is disposed, never attached to the next view", async () => {
  let resolve, signal
  const accepted = [], disposed = [], asset = {}
  const close = policy.bo1AyaResourceLease((current) => { signal = current; return new Promise((done) => { resolve = done }) },
    (item) => accepted.push(item), (item) => disposed.push(item), () => assert.fail())
  await tick()
  close(); resolve(asset); await tick()
  assert.equal(signal.aborted, true)
  assert.deepEqual(accepted, [])
  assert.deepEqual(disposed, [asset])
})

test("image failure is surfaced once and context-loss listeners are removed", async () => {
  let failures = 0
  const close = policy.bo1AyaResourceLease(async () => { throw new Error("image 404") }, () => assert.fail(), () => assert.fail(), () => failures++)
  await tick(); close()
  assert.equal(failures, 1)
  const canvas = new EventTarget()
  const detach = policy.bo1AyaWatchContextLoss(canvas, () => failures++)
  const event = new Event("webglcontextlost", { cancelable: true })
  canvas.dispatchEvent(event)
  assert.equal(event.defaultPrevented, true)
  assert.equal(failures, 2)
  detach(); canvas.dispatchEvent(new Event("webglcontextlost"))
  assert.equal(failures, 2)
})

test("2D fallback uses only real supplied metadata, including an empty wardrobe", async () => {
  const { default: Fallback } = await import(moduleUrl("./bo1_aya_3DFallback.tsx"))
  const props = { garments: [garment], reason: "WebGL indisponible", onReturnToClassic() {}, onOpenPassport() {} }
  const html = renderToStaticMarkup(createElement(Fallback, props))
  assert.match(html, /Jacket/)
  assert.match(html, /Black/)
  assert.match(html, /View Item Details/)
  assert.match(html, /Back to Classic View/)
  assert.ok(!html.replace(/<[^>]*>/g, "").includes(id))
  assert.match(renderToStaticMarkup(createElement(Fallback, { ...props, garments: [] })), /wardrobe is empty/)
  assert.match(renderToStaticMarkup(createElement(Fallback, { ...props, garments: [{ ...garment, image_url: "" }] })), /Photo unavailable/)
  assert.equal(policy.bo1AyaImmersiveFeatured([garment]), garment)
  assert.equal(policy.bo1AyaImmersiveFeatured([]), null)
})

test("accessible HTML information survives before any scene or WebGL initialization", async () => {
  const { default: Immersive } = await import(moduleUrl("./bo1_aya_ImmersiveWardrobe3D.tsx"))
  const props = { garments: [garment], paused: false, onOpenPassport() {}, onReturnToClassic() {} }
  const html = renderToStaticMarkup(createElement(Immersive, props))
  for (const text of ["Jacket", "Black", "Autumn", "Zoom In", "Reset", "View Item Details"]) assert.ok(html.includes(text))
  assert.ok(!html.replace(/<[^>]*>/g, "").includes(id))
  assert.match(renderToStaticMarkup(createElement(Immersive, { ...props, garments: [] })), /Your wardrobe is empty/)
})

test("texture downsizing preserves ratio and disposes both bitmap and Three texture", async () => {
  const { bo1AyaLoadGarmentTexture } = await import(moduleUrl("./bo1_aya_immersiveTexture.ts"))
  const originals = { fetch: globalThis.fetch, bitmap: globalThis.createImageBitmap, document: globalThis.document }
  let bitmapCloses = 0, textureDisposes = 0
  let canvas
  try {
    globalThis.fetch = async (_url, options) => {
      assert.equal(options.mode, "cors"); assert.equal(options.credentials, "omit")
      return new Response(new Blob(["synthetic image bytes for mocked decoding"]))
    }
    globalThis.createImageBitmap = async () => ({ width: 2048, height: 1024, close: () => bitmapCloses++ })
    globalThis.document = { createElement: () => (canvas = { width: 0, height: 0, getContext: () => ({ drawImage() {} }) }) }
    const asset = await bo1AyaLoadGarmentTexture("http://127.0.0.1:8761/test", new AbortController().signal)
    assert.equal(canvas.width, 1024); assert.equal(canvas.height, 512); assert.equal(asset.aspect, 2)
    assert.equal(bitmapCloses, 1)
    asset.texture.addEventListener("dispose", () => textureDisposes++)
    asset.dispose(); asset.dispose()
    assert.equal(textureDisposes, 1); assert.equal(canvas.width, 0)
    globalThis.fetch = async () => new Response(null, { status: 404 })
    await assert.rejects(bo1AyaLoadGarmentTexture("http://127.0.0.1:8761/test", new AbortController().signal), /unavailable/)
  } finally {
    globalThis.fetch = originals.fetch
    if (originals.bitmap === undefined) delete globalThis.createImageBitmap; else globalThis.createImageBitmap = originals.bitmap
    if (originals.document === undefined) delete globalThis.document; else globalThis.document = originals.document
  }
})

test("integration is lazy, keeps existing modes and passport, and imports no agent into the scene", () => {
  const page = readFileSync(new URL("../../pages/bo1_aya_WardrobePage.tsx", import.meta.url), "utf8")
  const scene = readFileSync(new URL("./bo1_aya_ImmersiveScene.tsx", import.meta.url), "utf8")
  const wrapper = readFileSync(new URL("./bo1_aya_ImmersiveWardrobe3D.tsx", import.meta.url), "utf8")
  assert.match(page, /lazy\(\(\) => import\("\.\.\/components\/bo1_aya\/bo1_aya_ImmersiveWardrobe3D"\)\)/)
  assert.match(wrapper, /lazy\(\(\) => import\("\.\/bo1_aya_ImmersiveScene"\)\)/)
  for (const component of ["BO1AyaAIWardrobeGallery", "BO1AyaWardrobeInsights", "BO1AyaImmersiveWardrobe3D", "BO1AyaWardrobeNavigation"]) assert.ok(page.includes(component))
  assert.match(page, /onOpenPassport=\{setSelectedPassportId\}/)
  assert.match(scene, /frameloop="demand"/)
  assert.match(scene, /if \(progress < 1\) invalidate\(\)/)
  assert.match(wrapper, /prefers-reduced-motion: reduce/)
  assert.doesNotMatch(scene + wrapper, /\.chat\(|Groq|LangGraph|request_confirmation/)
})
