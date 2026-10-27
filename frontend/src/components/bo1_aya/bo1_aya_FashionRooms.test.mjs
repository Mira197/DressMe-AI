import assert from "node:assert/strict"
import { readFileSync, existsSync } from "node:fs"
import { createRequire } from "node:module"
import { dirname, resolve } from "node:path"
import { fileURLToPath, pathToFileURL } from "node:url"
import { test } from "node:test"
import ts from "typescript"
import React from "react"
import { renderToStaticMarkup } from "react-dom/server"

const dir = dirname(fileURLToPath(import.meta.url)), require = createRequire(import.meta.url), modules = new Map()
function load(file) {
  if (modules.has(file)) return modules.get(file)
  let js = ts.transpileModule(readFileSync(file,"utf8"),{compilerOptions:{jsx:ts.JsxEmit.ReactJSX,module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText
  js = js.replace(/import\s+["'][^"']+\.css["'];?/g,"").replace(/(from\s+|import\s*\()(["'])([^"']+)\2/g,(_,prefix,q,spec)=>{
    const dep = spec.startsWith(".") ? ["",".ts",".tsx"].map(ext=>resolve(dirname(file),spec+ext)).find(existsSync) : null
    return prefix+q+(dep?load(dep):pathToFileURL(require.resolve(spec)).href)+q
  })
  const url = "data:text/javascript;base64,"+Buffer.from(js).toString("base64");modules.set(file,url);return url
}
const policy = await import(load(resolve(dir,"bo1_aya_fashionRoomsPolicy.ts")))
const Stage = (await import(load(resolve(dir,"bo1_aya_FashionRoomStage.tsx")))).default
const Rooms = (await import(load(resolve(dir,"bo1_aya_FashionRooms.tsx")))).default
const corners = policy.BO1_AYA_FASHION_ROOMS.flatMap(r=>r.corners.map(c=>c[0]))
const item = id => ({metadata:{garment_id:id,category:"jacket",color:"black"},image_url:"",updated_at:"2026-01-01"})
const consumed = (id,corner="Outerwear Lab") => ({garment_id:id,status:"consumed",final_corner:corner,final_universe:["Perfume Bar","Makeup Artist Studio","Skincare Spa","Nail Bar","Hair Accessories","Bag Boutique","Jewelry Box","Watch & Shades"].includes(corner)?"Vanity Lounge":"Wardrobe Studio",confirmed_at:"2026-01-01T00:00:00Z"})
const groups = (items,records) => policy.bo1AyaRoomsGroups(items,new Map(records))

test("exact fifteen existing corners in four primary rooms, Sport included once",()=>{
 const old = readFileSync(resolve(dir,"bo1_aya_fashionUniversePolicy.ts"),"utf8")
 assert.equal(corners.length,15);assert.equal(new Set(corners).size,15)
 for(const c of corners) assert.ok(old.includes(JSON.stringify(c)))
 assert.deepEqual(policy.BO1_AYA_FASHION_ROOMS.map(r=>r.corners.length),[5,5,2,3])
 assert.equal(policy.bo1AyaRoomForCorner("Sport Corner").id,"wardrobe")
})
test("navigation preserves each room collection and gallery mode through home and another room",()=>{
 let nav = policy.bo1AyaRoomsNavigate(policy.bo1AyaRoomsInitial,{type:"corner",corner:"Perfume Bar"})
 nav = policy.bo1AyaRoomsNavigate(nav,{type:"mode",mode:"gallery"})
 nav = policy.bo1AyaRoomsNavigate(nav,{type:"home"})
 nav = policy.bo1AyaRoomsNavigate(nav,{type:"room",id:"wardrobe"})
 nav = policy.bo1AyaRoomsNavigate(nav,{type:"room",id:"beauty"})
 assert.equal(nav.selections.beauty,"Perfume Bar");assert.equal(nav.modes.beauty,"gallery")
 assert.equal(policy.bo1AyaRoomsNavigate(nav,{type:"corner",corner:"fake"}),nav)
})
test("only matching consumed assignments count; predictions and all unresolved statuses are excluded",()=>{
 const rows=["a","b","c","d","e"].map(item)
 const map=groups(rows,rows.map((r,i)=>[r.metadata.garment_id,{...consumed(r.metadata.garment_id),status:["consumed","pending","expired","rejected","predicted_unverified"][i]}]))
 assert.deepEqual(map.get("Outerwear Lab").map(r=>r.metadata.garment_id),["a"])
})
test("absent, mismatched, duplicate and invalid universe identities never inflate galleries",()=>{
 const map=groups([item("a"),item("a"),item("b"),item("c"),item("d")],[
 ["a",consumed("a")],["b",consumed("other")],["c",{...consumed("c"),final_universe:"Vanity Lounge"}],["d",{...consumed("d"),confirmed_at:null}],["missing",consumed("missing")]])
 assert.equal([...map.values()].flat().length,1)
})
test("a confirmed correction moves the visible article without modifying category or image",()=>{
 const article={...item("a"),image_url:"/api/bo1-aya/garments/a/image"}, before=JSON.stringify(article)
 const map=groups([article],[["a",consumed("a","Knit & Tops")]])
 assert.equal(map.get("Knit & Tops")[0],article);assert.equal(map.get("Outerwear Lab").length,0)
 assert.equal(JSON.stringify(article),before)
})
test("status distinguishes full outage, partial failure, loading and genuinely empty collections",()=>{
 const rows=[item("a"),item("b")], known=new Map([["a",null]])
 assert.equal(policy.bo1AyaRoomsStatus(rows,known,["b"],false,null),"partial")
 assert.equal(policy.bo1AyaRoomsStatus(rows,new Map(),["a","b"],false,null),"error")
 assert.equal(policy.bo1AyaRoomsStatus(rows,new Map(),[],false,null),"loading")
 assert.equal(policy.bo1AyaRoomsStatus([],new Map(),[],false,"offline"),"error")
 assert.equal(policy.bo1AyaRoomsStatus([],new Map(),[],false,null),"ready")
 assert.equal(policy.bo1AyaRoomsStatus(rows,known,[],true,null),"loading")
})
test("React stage maps every hotspot to the approved corner and keyboard-native button",()=>{
 const map=groups([],[])
 for(const room of policy.BO1_AYA_FASHION_ROOMS){
  const html=renderToStaticMarkup(React.createElement(Stage,{room,interactive:true,groups:map}))
  assert.equal((html.match(/data-room-corner=/g)||[]).length,room.corners.length)
  for(const [corner,label] of room.corners) {assert.ok(html.includes(corner.replaceAll("&","&amp;")));assert.ok(html.includes(label.replaceAll("&","&amp;")))}
  assert.match(html,/type="button"/);assert.match(html,/aria-pressed="false"/)
 }
})
test("sneaker niches use the actual confirmed article image and passport callback, no invented footwear",()=>{
 const article={...item("a"),image_url:"/api/bo1-aya/garments/a/image"}
 const room=policy.BO1_AYA_FASHION_ROOMS.find(r=>r.id==="sneaker")
 const html=renderToStaticMarkup(React.createElement(Stage,{room,interactive:true,groups:groups([article],[["a",consumed("a","Sneaker Station")]]),selectedId:"a"}))
 assert.match(html,/stage-product is-selected/);assert.match(html,/garments\/a\/image/);assert.match(html,/data-room-article="a"/)
})
test("room covers are decorative and never nest buttons inside their parent room card",()=>{
 const html=renderToStaticMarkup(React.createElement(Stage,{room:policy.BO1_AYA_FASHION_ROOMS[0],groups:groups([],[])}))
 assert.doesNotMatch(html,/<button/);assert.match(html,/aria-hidden="true"/);assert.match(html,/Décor illustratif/)
})
test("React rooms show confirmed counts and errors without fabrication",()=>{
 const props={items:[item("a")],assignments:new Map([["a",consumed("a")]]),failures:[],loading:false,error:null,active:true,onArticle(){},onArrange(){},onRefresh(){}}
 const html=renderToStaticMarkup(React.createElement(Rooms,props))
 assert.equal((html.match(/data-room="/g)||[]).length,4);assert.match(html,/1 pièce\(s\) confirmée/);assert.doesNotMatch(html,/Aperçu local|PHOTO TEST/)
 const offline=renderToStaticMarkup(React.createElement(Rooms,{...props,error:"offline",assignments:new Map()}))
 assert.match(offline,/role="alert"/);assert.doesNotMatch(offline,/smart-empty|0 pièce\(s\) confirmée/)
})
test("styles are scoped and preserve furniture, mobile, keyboard and reduced motion",()=>{
 const css=readFileSync(resolve(dir,"bo1_aya_FashionRooms.css"),"utf8")
 for(const token of [".vanity-mirror",".niches",".showcase",".rail","focus-visible","prefers-reduced-motion","max-width:580px"])assert.ok(css.includes(token))
 assert.doesNotMatch(css,/(^|\n)(body|:root|html|\.sidebar|\.topbar)\s*\{/)
 assert.match(css,/@keyframes bo1-rooms-fade-in/)
})
test("one existing hook/chat/passport and strict decision mapper remain the integration boundary",()=>{
 const read=name=>readFileSync(resolve(dir,name),"utf8")
 const universe=read("bo1_aya_FashionUniverse.tsx"), page=read("../../pages/bo1_aya_WardrobePage.tsx"), rooms=read("bo1_aya_FashionRooms.tsx")
 assert.equal((universe.match(/useBO1AyaFashionUniverse\(items/g)||[]).length,1)
 assert.equal((page.match(/<BO1AyaAgentChat /g)||[]).length,1)
 assert.match(page,/fashionReview=\{fashionAssignments.get\(selectedPassportId\)\}/)
 assert.doesNotMatch(rooms,/fetch\(|fashionDecide|confirmAdd|localStorage|Math.random/)
 assert.match(universe,/prepared.current.has/);assert.doesNotMatch(universe,/state.decide\("approve"\)/)
})

