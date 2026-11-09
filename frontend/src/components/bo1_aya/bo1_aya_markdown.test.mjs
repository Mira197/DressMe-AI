import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const source = readFileSync(
  new URL("./bo1_aya_markdownParser.ts", import.meta.url),
  "utf8",
)
const compiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText

const {
  bo1AyaSanitizeUrl,
  bo1AyaParseInline,
  bo1AyaParseMarkdownBlocks,
  bo1AyaFilterTechnicalIds,
  bo1AyaSplitTableCellLines,
} = await import(
  `data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`
)

test("table cells split only explicit line separators without interpreting arbitrary HTML", () => {
  const cell = "Chemise<br>blanche<BR />**formelle**"
  assert.deepEqual(bo1AyaSplitTableCellLines(cell), [
    "Chemise",
    "blanche",
    "**formelle**",
  ])
  assert.deepEqual(
    bo1AyaSplitTableCellLines("<img src=x onerror=alert(1)><br onload=evil()>"),
    ["<img src=x onerror=alert(1)><br onload=evil()>"],
  )
  const blocks = bo1AyaParseMarkdownBlocks(
    "| Vêtement | Détails |\n|---|---|\n| Chemise | blanc<br>formel<br>printemps |",
  )
  assert.equal(blocks[0].type, "table")
  assert.deepEqual(bo1AyaSplitTableCellLines(blocks[0].rows[0][1]), [
    "blanc",
    "formel",
    "printemps",
  ])
  const view = readFileSync(
    new URL("./bo1_aya_MarkdownView.tsx", import.meta.url),
    "utf8",
  )
  assert.match(view, /bo1AyaSplitTableCellLines\(cell\)\.map/)
  assert.match(view, /lineIndex > 0 && <br \/>/)
  assert.doesNotMatch(view, /dangerouslySetInnerHTML/)
})

// 1. Gras et Italique
test("Markdown inline : gras (** et __)", () => {
  const tokens = bo1AyaParseInline("**Couleur :** blanc")
  assert.equal(tokens.length, 2)
  assert.equal(tokens[0].type, "bold")
  assert.deepEqual(tokens[0].children, [{ type: "text", text: "Couleur :" }])
  assert.equal(tokens[1].type, "text")
  assert.equal(tokens[1].text, " blanc")

  const underscoreTokens = bo1AyaParseInline("__Style formel__")
  assert.equal(underscoreTokens.length, 1)
  assert.equal(underscoreTokens[0].type, "bold")
  assert.deepEqual(underscoreTokens[0].children, [
    { type: "text", text: "Style formel" },
  ])
})

test("Markdown inline : italique (* et _) et gras-italique (***)", () => {
  const italicStar = bo1AyaParseInline("*décontracté*")
  assert.equal(italicStar[0].type, "italic")
  assert.deepEqual(italicStar[0].children, [
    { type: "text", text: "décontracté" },
  ])

  const italicUnderscore = bo1AyaParseInline("_été_")
  assert.equal(italicUnderscore[0].type, "italic")

  const boldItalic = bo1AyaParseInline("***pièce maîtresse***")
  assert.equal(boldItalic[0].type, "bold-italic")
  assert.deepEqual(boldItalic[0].children, [
    { type: "text", text: "pièce maîtresse" },
  ])
})

// 2. Tableaux Markdown
test("Tableaux Markdown : en-têtes, séparateur et lignes", () => {
  const tableContent = `
| Vêtement | Catégorie | Couleur |
|---|---|---|
| Chemise blanche | shirt | white |
| Jean brut | jeans | blue |
`.trim()

  const blocks = bo1AyaParseMarkdownBlocks(tableContent)
  assert.equal(blocks.length, 1)
  assert.equal(blocks[0].type, "table")

  const table = blocks[0]
  assert.deepEqual(table.headers, ["Vêtement", "Catégorie", "Couleur"])
  assert.equal(table.rows.length, 2)
  assert.deepEqual(table.rows[0], ["Chemise blanche", "shirt", "white"])
  assert.deepEqual(table.rows[1], ["Jean brut", "jeans", "blue"])
})

test("Tableaux Markdown : alignements de colonnes", () => {
  const tableWithAlign = `
| Gauche | Centre | Droite |
|:---|:---:|---:|
| 1 | 2 | 3 |
`.trim()

  const blocks = bo1AyaParseMarkdownBlocks(tableWithAlign)
  assert.equal(blocks[0].type, "table")
  assert.deepEqual(blocks[0].alignments, ["left", "center", "right"])
})

// 3. Listes à puces et listes ordonnées
test("Listes : non ordonnées (- et *)", () => {
  const listContent = `
- Chemise blanche
- Veste noire
* Jean droit
`.trim()

  const blocks = bo1AyaParseMarkdownBlocks(listContent)
  assert.equal(blocks.length, 1)
  assert.equal(blocks[0].type, "unordered-list")
  assert.deepEqual(blocks[0].items, [
    "Chemise blanche",
    "Veste noire",
    "Jean droit",
  ])
})

test("Listes : ordonnées (1. 2. 3.)", () => {
  const listContent = `
1. Première étape : scanner l'image
2. Deuxième étape : vérifier les suggestions
3. Troisième étape : valider l'ajout
`.trim()

  const blocks = bo1AyaParseMarkdownBlocks(listContent)
  assert.equal(blocks.length, 1)
  assert.equal(blocks[0].type, "ordered-list")
  assert.deepEqual(blocks[0].items, [
    "Première étape : scanner l'image",
    "Deuxième étape : vérifier les suggestions",
    "Troisième étape : valider l'ajout",
  ])
})

// 4. Titres et Paragraphes
test("Titres : H1, H2, H3", () => {
  const content = `
# Suggestions de style
## Analyse vestimentaire
### Détails techniques
`.trim()

  const blocks = bo1AyaParseMarkdownBlocks(content)
  assert.equal(blocks.length, 3)
  assert.deepEqual(blocks[0], {
    type: "heading",
    level: 1,
    text: "Suggestions de style",
  })
  assert.deepEqual(blocks[1], {
    type: "heading",
    level: 2,
    text: "Analyse vestimentaire",
  })
  assert.deepEqual(blocks[2], {
    type: "heading",
    level: 3,
    text: "Détails techniques",
  })
})

test("Paragraphes et retours à la ligne", () => {
  const content = `Premier paragraphe avec du texte.

Deuxième paragraphe avec une première ligne
et une seconde ligne continue.`

  const blocks = bo1AyaParseMarkdownBlocks(content)
  assert.equal(blocks.length, 2)
  assert.equal(blocks[0].type, "paragraph")
  assert.deepEqual(blocks[0].lines, ["Premier paragraphe avec du texte."])
  assert.equal(blocks[1].type, "paragraph")
  assert.deepEqual(blocks[1].lines, [
    "Deuxième paragraphe avec une première ligne",
    "et une seconde ligne continue.",
  ])
})

// 5. Liens sécurisés
test("Liens : URLs valides autorisées (http, https, mailto, relatif, ancre)", () => {
  assert.equal(
    bo1AyaSanitizeUrl("https://dressme.ai/wardrobe"),
    "https://dressme.ai/wardrobe",
  )
  assert.equal(
    bo1AyaSanitizeUrl("http://localhost:8443"),
    "http://localhost:8443",
  )
  assert.equal(
    bo1AyaSanitizeUrl("mailto:support@dressme.ai"),
    "mailto:support@dressme.ai",
  )
  assert.equal(bo1AyaSanitizeUrl("/wardrobe"), "/wardrobe")
  assert.equal(bo1AyaSanitizeUrl("#section-details"), "#section-details")

  const tokens = bo1AyaParseInline(
    "Consultez [mon dressing](/wardrobe) dès maintenant.",
  )
  const linkToken = tokens.find((t) => t.type === "link")
  assert.ok(linkToken)
  assert.equal(linkToken.href, "/wardrobe")
  assert.equal(linkToken.text, "mon dressing")
})

// 6. Contenus potentiellement malveillants : filtrage d'URLs dangereuses
test("Sécurité : blocage des URLs dangereuses (javascript:, data:, vbscript:, file:)", () => {
  assert.equal(bo1AyaSanitizeUrl("javascript:alert(1)"), null)
  assert.equal(bo1AyaSanitizeUrl("JAVASCRIPT:alert('xss')"), null)
  assert.equal(
    bo1AyaSanitizeUrl(
      "data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==",
    ),
    null,
  )
  assert.equal(bo1AyaSanitizeUrl("vbscript:MsgBox('xss')"), null)
  assert.equal(bo1AyaSanitizeUrl("file:///etc/passwd"), null)

  const tokens = bo1AyaParseInline(
    "Cliquez [ici](javascript:alert('pwned')) pour gagner.",
  )
  const linkToken = tokens.find((t) => t.type === "link")
  assert.ok(linkToken)
  assert.equal(linkToken.href, null) // Inactive and safe!
  assert.equal(linkToken.text, "ici")
})

// 7. Contenus potentiellement malveillants : neutralisation HTML / XSS
test("Sécurité : les balises HTML brutes (<script>, <img>) sont neutralisées en texte brut", () => {
  const xssContent =
    "Tentative <script>alert('xss')</script> et <img src=x onerror=alert(1)>"
  const tokens = bo1AyaParseInline(xssContent)

  // Every token is a pure text token, NEVER injected as raw HTML
  assert.ok(tokens.every((t) => t.type === "text"))
  const fullText = tokens.map((t) => t.text).join("")
  assert.equal(fullText, xssContent)
})

// 8. Code inline et blocs de code
test("Code : inline et bloc de code", () => {
  const inlineCode = bo1AyaParseInline("Attribut `sleeve_length` détecté.")
  assert.equal(inlineCode[1].type, "code")
  assert.equal(inlineCode[1].text, "sleeve_length")

  const blockCode = `
\`\`\`json
{
  "category": "shirt",
  "color": "white"
}
\`\`\`
`.trim()

  const blocks = bo1AyaParseMarkdownBlocks(blockCode)
  assert.equal(blocks.length, 1)
  assert.equal(blocks[0].type, "code-block")
  assert.equal(blocks[0].language, "json")
  assert.ok(blocks[0].code.includes('"category": "shirt"'))
})

// 9. Préservation de la réponse complexe d'un LLM
test("Réponse LLM complète : texte, gras, tableau et listes", () => {
  const llmResponse = `Voici l'analyse détaillée de votre sélection :

**Couleur principale :** blanc
**Style estimé :** formel

| Vêtement | Catégorie | Couleur | Saison |
|---|---|---|---|
| Chemise Oxford | shirt | white | spring |
| Pantalon tailleur | trousers | navy | all_seasons |

Suggestions pour compléter la tenue :
- Ajouter une ceinture en cuir marron
- Associer avec des mocassins habillés`

  const blocks = bo1AyaParseMarkdownBlocks(llmResponse)
  assert.equal(blocks.length, 5)
  assert.equal(blocks[0].type, "paragraph")
  assert.equal(blocks[1].type, "paragraph")
  assert.equal(blocks[2].type, "table")
  assert.equal(blocks[3].type, "paragraph")
  assert.equal(blocks[4].type, "unordered-list")
})

// 10. Non-divulgation des identifiants techniques (sécurité / vie privée)
test("Filtrage des identifiants techniques : suppression de la colonne ID d'un tableau", () => {
  const tableWithIds = `
| ID | Vêtement | Catégorie | Couleur |
|---|---|---|---|
| 61e44353-066b-48c8-b5ef-1a7356230bf7 | Chemise blanche | shirt | white |
| 82f55464-177c-59d9-c6fa-2b8467341cf8 | Jean brut | jeans | blue |
`.trim()

  const filtered = bo1AyaFilterTechnicalIds(tableWithIds)
  assert.ok(!filtered.includes("61e44353"))
  assert.ok(!filtered.includes("82f55464"))
  assert.ok(!filtered.includes("ID"))
  assert.ok(filtered.includes("Chemise blanche"))
  assert.ok(filtered.includes("Jean brut"))

  const blocks = bo1AyaParseMarkdownBlocks(tableWithIds)
  assert.equal(blocks.length, 1)
  assert.equal(blocks[0].type, "table")
  const table = blocks[0]
  assert.deepEqual(table.headers, ["Vêtement", "Catégorie", "Couleur"])
  assert.deepEqual(table.rows[0], ["Chemise blanche", "shirt", "white"])
  assert.deepEqual(table.rows[1], ["Jean brut", "jeans", "blue"])
})

test("Filtrage des identifiants techniques : suppression de la colonne 'ID du vêtement'", () => {
  const tableWithFrId = `
| Vêtement | ID du vêtement | Catégorie | Couleur |
|:---|:---|:---|:---|
| Chemise lin | 3fa85f64-5717-4562-b3fc-2c963f66afa6 | Tops | blanc |
`.trim()

  const blocks = bo1AyaParseMarkdownBlocks(tableWithFrId)
  assert.equal(blocks[0].type, "table")
  assert.deepEqual(blocks[0].headers, ["Vêtement", "Catégorie", "Couleur"])
  assert.deepEqual(blocks[0].rows[0], ["Chemise lin", "Tops", "blanc"])
})

test("Filtrage des identifiants techniques : suppression des UUIDs inline et maintien de la syntaxe", () => {
  const inlineLeakingText =
    "Votre chemise (ID 61e44353-066b-48c8-b5ef-1a7356230bf7) est enregistrée pour le printemps."
  const filtered = bo1AyaFilterTechnicalIds(inlineLeakingText)

  assert.equal(filtered, "Votre chemise est enregistrée pour le printemps.")
  assert.ok(!filtered.includes("61e44353"))
  assert.ok(!filtered.includes("ID"))
})

test("Filtrage des identifiants techniques : préservation des parenthèses informatives non techniques", () => {
  const textWithSafeParens =
    "Votre veste en laine (taille M, hiver) est parfaite avec votre pantalon (bleu marine)."
  const filtered = bo1AyaFilterTechnicalIds(textWithSafeParens)

  assert.equal(filtered, textWithSafeParens)
})
