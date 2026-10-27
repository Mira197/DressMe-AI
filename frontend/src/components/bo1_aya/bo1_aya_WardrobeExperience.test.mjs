import assert from "node:assert/strict"
import { existsSync, readFileSync } from "node:fs"
import { createRequire } from "node:module"
import { dirname, resolve } from "node:path"
import { fileURLToPath, pathToFileURL } from "node:url"
import { test } from "node:test"
import ts from "typescript"
import React from "react"
import { renderToStaticMarkup } from "react-dom/server"
const root = dirname(fileURLToPath(import.meta.url)), require = createRequire(import.meta.url), modules = new Map()
function moduleUrl(file) {
  if (modules.has(file)) return modules.get(file)
  const source = readFileSync(file, "utf8")
  let js = ts.transpileModule(source, { compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText
  js = js.replace(/import\s+["'][^"']+\.css["'];?/g, "")
  js = js.replace(/(from\s+|import\s*\()(["'])([^"']+)\2/g, (_, prefix, quote, specifier) => {
    const dependency = specifier.startsWith(".") ? ["", ".ts", ".tsx"].map(ext => resolve(dirname(file), specifier + ext)).find(existsSync) : null
    return prefix + quote + (dependency ? moduleUrl(dependency) : pathToFileURL(require.resolve(specifier)).href) + quote
  })
  const result = `data:text/javascript;base64,${Buffer.from(js).toString("base64")}`; modules.set(file, result); return result
}
const read = name => readFileSync(resolve(root, name), "utf8")
test("real React navigation has two primary destinations and all legacy display choices", async () => {
  const Navigation = (await import(moduleUrl(resolve(root, "bo1_aya_WardrobeNavigation.tsx")))).default
  const html = renderToStaticMarkup(React.createElement(Navigation, { value: "classic", onChange() {}, onOutfits() {} }))
  assert.match(html, /Mon dressing/); assert.match(html, /My Fashion Rooms/)
  for (const value of ["classic", "gallery", "immersive", "insights"]) assert.ok(html.includes(`value="${value}"`))
  assert.match(html, /aria-current="page"/)
})
test("assistant close and obstruction hide the same mounted conversation rather than unmounting it", async () => {
  const Assistant = (await import(moduleUrl(resolve(root, "bo1_aya_AyaFloatingAssistant.tsx")))).default
  for (const props of [{ open: false, obstructed: false }, { open: true, obstructed: true }]) {
    const html = renderToStaticMarkup(React.createElement(Assistant, { ...props, onToggle() {} }, React.createElement("p", null, "Réponse existante")))
    assert.match(html, /Réponse existante/); assert.match(html, /hidden=""/)
  }
  const page = read("../../pages/bo1_aya_WardrobePage.tsx")
  assert.doesNotMatch(page, /chatOpen &&/)
  assert.match(page, /fashionPending/)
})
test("single add flow supports one or many photos, explicit review, category corrections and no camera claim", async () => {
  const Flow = (await import(moduleUrl(resolve(root, "bo1_aya_AddPieceFlow.tsx")))).default
  const html = renderToStaticMarkup(React.createElement(Flow, { onClose() {}, onAdded: async () => {}, onArrange() {}, imageUrl: x => x,
    Button: ({ children, ...props }) => React.createElement("button", props, children) }))
  assert.match(html, /multiple=""/); assert.match(html, /Me proposer une collection après l’ajout/)
  assert.match(html, /Ajouter les pièces vérifiées/); assert.doesNotMatch(html, /getUserMedia|capture=/)
  const scanner = read("bo1_aya_SmartClosetScanner.tsx")
  assert.match(scanner, /maxLength=\{80\}/); assert.match(scanner, /if \(addLockRef.current\) return/)
  assert.match(scanner, /onSaved\?\.\(saved\)/)
})
test("post-add arrangement never retries an add and only runs after opt-in and a saved article", () => {
  const flow = read("bo1_aya_AddPieceFlow.tsx"), collection = read("bo1_aya_FashionUniverse.tsx")
  assert.match(flow, /if \(suggest && saved.current.length\) onArrange/)
  assert.doesNotMatch(flow + collection, /confirmAdd\(/)
  assert.match(collection, /prepared.current.has/); assert.match(collection, /completed.current.has/)
  assert.match(collection, /state.createReview\(\)/); assert.doesNotMatch(collection, /state.decide\("approve"\)/)
})
test("collections now use the approved rooms while retaining authoritative groups and partial results", () => {
  const source = read("bo1_aya_FashionUniverse.tsx")
  const rooms = read("bo1_aya_FashionRooms.tsx"), policy = read("bo1_aya_fashionRoomsPolicy.ts")
  assert.match(source, /BO1AyaFashionRooms/)
  assert.match(rooms, /bo1AyaRoomsGroups/); assert.match(rooms, /compteurs sont partiels/)
  assert.match(policy, /result\?\.status !== "consumed"/)
  assert.match(source, /onOpenArticle\(id\)/)
})
test("advanced scores and article passport remain accessible but outside the primary path", () => {
  const review = read("bo1_aya_FashionReviewPanel.tsx"), passport = read("bo1_aya_DigitalGarmentPassport.tsx")
  assert.doesNotMatch(review, /Trouvez sa place dans votre univers/)
  assert.match(review, /Détails de l’analyse/); assert.match(review, /Ces scores ne sont pas des probabilités/)
  assert.match(review, /checked=\{state.ack\}/); assert.match(review, /state.decide\("approve"\)/)
  for (const action of ["Ranger dans une collection", "Essayer cette pièce", "Retirer du dressing", "Demander à Aya"]) assert.ok(passport.includes(action))
  assert.match(passport, /Dates et passeport numérique/)
})
test("all new styles are BO1 scoped, responsive, keyboard focused and reduced-motion aware", () => {
  const css = read("bo1_aya_WardrobeExperience.css")
  assert.match(css, /max-width:650px/); assert.match(css, /prefers-reduced-motion/); assert.match(css, /focus-visible/)
  assert.doesNotMatch(css, /(^|\n)(body|html|\.sidebar|\.topbar|\.chat)\s*\{/)
})
