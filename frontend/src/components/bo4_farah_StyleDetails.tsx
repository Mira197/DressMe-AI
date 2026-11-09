import type { CSSProperties } from "react"
import type { Analysis, Assessment, ConfirmedAttributes } from "../services/bo4_farah_shopping_api"
import { Layers } from "lucide-react"
import { fashionLabel } from "../services/bo4_farah_shopping_language"

const colors:Record<string,string>={noir:"#272326",blanc:"#fffefa",beige:"#d8c4a6",bleu:"#536d96",marron:"#795744",gris:"#a4a2a4",rouge:"#b84449",rose:"#daa4b2",vert:"#6c8266",jaune:"#e3cb66",orange:"#c8884d",violet:"#8a729d"}
const titles:Record<string,string>={color:"Colour",pattern:"Pattern",texture:"Surface texture",silhouette:"Cut",length:"Length"}
colors.ivoire="#f3eddb"
export function ComparisonFacts({result,ownedId}:{result:Analysis;ownedId?:string}) {
 const assessment=result.purchase_assessment
 const pair=assessment?.piece_comparisons?.find(p=>p.owned_image_id===ownedId)||assessment?.piece_comparisons?.[0]
 const kind=pair?.criteria.find(c=>c.criterion==='garment_type')
 const exact=pair?.exact_image_match||!!result.image_evidence?.exact_match_image_ids.length
 const title=exact?'Same photo already saved':kind?.status==='same'?'Type already owned':kind?.status==='different'?'A different type of piece':'Your wardrobe comparison'
 const detail=exact?'This photo is already attached to a piece in your wardrobe.':kind?.status==='same'?'Compare the visible details below to see what this piece adds.':kind?.status==='different'?'Explore what this different design could bring to your wardrobe.':'The details below show what could be compared.'
 return <div className="bo4-comparison-verdict" role="status"><span aria-hidden="true"><Layers/></span><div><strong>{title}</strong><p>{detail}</p></div></div>
}
export function StyleSwatch({kind,value}:{kind:string;value:string}) {
 const style:CSSProperties=kind==="color"?{background:colors[value.toLowerCase()]|| (value==="multicolore"?"conic-gradient(#b95769,#d7b05c,#779384,#637ca2,#b95769)":"#e9e1dc")} : {}
 const pattern=value.includes("ray")?"stripe":value.includes("carreau")?"check":value.includes("imprim")?"print":"plain"
 return <span aria-hidden="true" className={`bo4-style-swatch ${kind==="pattern"?`bo4-pattern-${pattern}`:kind==="texture"?`bo4-texture-${value}`:kind}`} style={style}>{kind==="silhouette"?<svg viewBox="0 0 40 48"><path d={value==="ample"?"M11 7 3 16 7 24 11 21 8 42 32 42 29 21 33 24 37 16 29 7 25 10 15 10Z":value==="ajustée"?"M12 7 4 17 9 23 14 20 16 29 12 42 28 42 24 29 26 20 31 23 36 17 28 7 24 10 16 10Z":"M12 7 4 17 9 23 14 20 12 42 28 42 26 20 31 23 36 17 28 7 24 10 16 10Z"}/></svg>:kind==="length"?<svg viewBox="0 0 40 48"><path d={`M13 7H27L${value==="courte"?"30 26H10":value==="moyenne"?"31 34H9":"32 42H8"}Z`}/></svg>:null}</span>
}
export function StyleTags({values}:{values:ConfirmedAttributes}) {
 return <div className="bo4-style-tags">{Object.entries(values).filter(([,v])=>v).map(([key,value])=><span key={key}><StyleSwatch kind={key} value={value!}/>{fashionLabel(value)}</span>)}</div>
}
export default function StyleDetails({attributes}:{attributes:Assessment['attributes']}) {
 const available=attributes.filter(a=>a.candidate_value)
 return <><div className="bo4-style-grid">{available.map(a=>{
  const others=[...new Set((a.comparisons||[]).map(([,value])=>value).filter(v=>v!==a.candidate_value))]
  const text=a.status==="conflicting_confirmations"?"Conflicting details":a.status==="represented"?"Already represented":a.status==="new_in_snapshot"?"A different detail":a.status==="partially_different"?"Different from some pieces":"No comparison yet"
  return <article className="bo4-style-tile" key={a.attribute}><StyleSwatch kind={a.attribute} value={a.candidate_value!}/><div><span className="bo4-style-label">{titles[a.attribute]||a.attribute}</span><strong>{a.source==="automatic_visual_estimate"&&["pattern","texture"].includes(a.attribute)?`Looks ${fashionLabel(a.candidate_value).toLowerCase()}`:fashionLabel(a.candidate_value)}</strong><small>{text}</small></div>{others.length>0&&<div className="bo4-style-existing"><span>In your wardrobe</span><div>{others.map(value=><span key={value}><StyleSwatch kind={a.attribute} value={value}/>{fashionLabel(value)}</span>)}</div></div>}</article>
 })}</div>{!available.length&&<p>No reliable details could be extracted from this page or photo.</p>}{available.length>0&&<p className="bo4-style-footnote" title="Swatches illustrate the detected colour and pattern; they are not samples extracted from the product.">{available.some(a=>a.source==='product_page')?(available.some(a=>a.source==='automatic_visual_estimate')?'Details from the product page, with estimates from the photo.':'Details from the product page.'):available.some(a=>a.source==="automatic_visual_estimate")?'Details estimated from your photo; surface texture does not establish fabric composition.':'Details entered by you.'} </p>}</>
}
