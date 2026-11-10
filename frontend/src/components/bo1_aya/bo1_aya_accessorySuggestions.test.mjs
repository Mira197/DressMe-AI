import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const seasonPolicyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL('../../pages/bo1_aya_seasonPolicy.ts',import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext}}).outputText).toString('base64')
const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')
const read = name => readFileSync(new URL(name, import.meta.url), "utf8")
const compile = source => ts.transpileModule(source, {compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl).replace(/(?:\.\.\/)*pages\/bo1_aya_seasonPolicy/g, seasonPolicyUrl)
const url = source => "data:text/javascript;base64,"+Buffer.from(source).toString("base64")
const suggestionsUrl = url(compile(read("./bo1_aya_suggestionPolicy.ts")))
const suggestions = await import(suggestionsUrl)
const review = await import(url(compile(read("./bo1_aya_scannerReview.ts")).replace('"./bo1_aya_suggestionPolicy"',JSON.stringify(suggestionsUrl))))
const labels = await import(url(compile(read("./bo1_aya_passportPolicy.ts"))))
const proposal = category => ({
  predicted_category:category,category_matches:[{category,score:.4}],abstained:false,ambiguous:false,
  attribute_suggestions:Object.fromEntries(Object.entries({color:"gold",style:"formal",season:"summer",pattern:"solid",sleeve_length:"long",closure:"zipper"}).map(([key,value])=>[key,{matches:[{value,score:.4}],predicted:null,ambiguous:true,method:"clip_cosine"}])),
})

test("jewelry and beauty never inherit arbitrary seasonal clothing suggestions",()=>{
  for(const category of ["earrings","bracelet","perfume","lipstick","face_cream","watch","sunglasses","hair_clip","bag"]){
    const initial = suggestions.bo1AyaInitialAttributes(proposal(category))
    assert.equal(initial.season,null)
    assert.equal(initial.sleeve_length,"not_applicable")
    assert.equal(initial.closure,"not_applicable")
    assert.equal(initial.category,category)
  }
})
test("metallic colors are explicit appearance choices, not material claims or auto-confirmations",()=>{
  for(const color of ["gold","silver"]){
    const p = proposal("earrings");p.attribute_suggestions.color.matches[0].value=color
    const attrs=suggestions.bo1AyaInitialAttributes(p)
    assert.equal(attrs.color,color);assert.ok(suggestions.BO1_ATTRIBUTE_CHOICES.color.includes(color))
    assert.equal(suggestions.bo1AyaGetUncertaintyMap(p,attrs).color.isUncertain,true)
    assert.match(labels.bo1AyaTranslateAttributeValue(color),/Tone/)
  }
})
test("beauty bottle color and clothing pattern/style are not silently inferred",()=>{
  const beauty=suggestions.bo1AyaInitialAttributes(proposal("perfume"))
  assert.equal(beauty.color,null);assert.equal(beauty.style,null);assert.equal(beauty.pattern,null)
  const jewelry=suggestions.bo1AyaInitialAttributes(proposal("earrings"))
  assert.equal(jewelry.style,null);assert.equal(jewelry.pattern,null)
})
test("family-conflict abstention requires human choice rather than preselecting shoes",()=>{
  const p={...proposal("shoes"),predicted_category:null,abstained:true,ambiguous:true}
  assert.equal(suggestions.bo1AyaCategoryTop1(p),"shoes")
  assert.equal(suggestions.bo1AyaInitialAttributes(p).category,"")
})
test("manual all_seasons remains accepted and independent of an absent prediction",()=>{
  const p=proposal("earrings"),attrs={...suggestions.bo1AyaInitialAttributes(p),season:"all_seasons"}
  const summary=review.bo1AyaScannerReviewSummary(p,attrs,new Set(["season"]))
  assert.equal(summary.fields.season,"corrected")
  assert.ok(suggestions.BO1_ATTRIBUTE_CHOICES.season.includes("all_seasons"))
})
test("category edits clear inapplicable automatic values and still revoke garment selection",()=>{
  const source=read("./bo1_aya_SmartClosetScanner.tsx")
  assert.match(source,/bo1AyaAutomaticAttributeApplicable\(dependent, value\)/)
  assert.match(source,/next\[dependent\] = null/)
  assert.match(source,/bo1AyaScannerReviewAttributes\(current.attributes, next, current.confirmed, key\)/)
})
test("frontend catalogue covers exactly the backend's detailed classes, not corner names",()=>{
  const backend=read("../../../../ai/bo1_aya/bo1_aya_fashion_taxonomy.py")
  const keys=[...backend.matchAll(/FashionCategory\("([^"]+)"/g)].map(m=>m[1])
  assert.deepEqual([...review.bo1AyaScannerCategories].sort(),keys.sort())
  assert.equal(keys.length,32)
  assert.equal(review.bo1AyaScannerCategories.includes("Jewelry Box"),false)
  assert.equal(review.bo1AyaScannerValueLabel("earrings"),"Earrings")
})
