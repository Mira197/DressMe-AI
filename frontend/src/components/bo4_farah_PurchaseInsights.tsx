import { useEffect, useRef, useState, type ReactNode } from "react"
import { comparePurchases, identifyImage, uploadImage, validateFile, evaluateOutfit, imageUrl, type OutfitEvaluation, type Analysis, type AnalyzeRequest, type Comparison, type ConfirmedAttributes, type Upload } from "../services/bo4_farah_shopping_api"
import { articleName } from "../services/bo4_farah_product_state"
import StyleDetails, { ComparisonFacts } from "./bo4_farah_StyleDetails"
import GarmentCard from "./bo4_farah_GarmentCard"
import { fashionLabel, shoppingSnapshot, outfitEmptyMessage } from "../services/bo4_farah_shopping_language"

const labels:Record<string,string>={tops:"Top",bottoms:"Trousers or skirt",dresses:"Dress",outerwear:"Jacket or coat",footwear:"Shoes",bags:"Bag",accessories:"Accessory"}
const choices:Record<string,string[]>={color:["noir","blanc","beige","bleu","marron","gris","rouge","rose","vert","jaune","multicolore"],pattern:["uni","rayé","carreaux","imprimé"],texture:["smooth","grainy","knitted","ribbed","quilted"],silhouette:["ajustée","droite","ample"],length:["courte","moyenne","longue"]}
const names:Record<string,string>={color:"Colour",pattern:"Pattern",texture:"Surface texture",silhouette:"Cut",length:"Length"}
export function AttributeEditor({value,onChange}:{value:ConfirmedAttributes;onChange:(v:ConfirmedAttributes)=>void}) {
  return <details className="bo4-attributes"><summary><span>Refine the details</span><span aria-hidden="true">+</span></summary><p>A closer look at colour, pattern and shape.</p><div>{Object.entries(choices).map(([key,values])=><label key={key}>{names[key]}<select aria-label={names[key]} value={value[key as keyof ConfirmedAttributes]||""} onChange={e=>onChange({...value,[key]:e.target.value||null})}><option value="">Not specified</option>{values.map(v=><option key={v} value={v}>{fashionLabel(v)}</option>)}</select></label>)}</div></details>
}

type Photo={image:string;label:string}
function LookDialog({children,onDismiss}:{children:ReactNode;onDismiss:()=>void}) {
 const dialog=useRef<HTMLDialogElement>(null)
 useEffect(()=>{
  const trigger=document.activeElement as HTMLElement|null
  const node=dialog.current
  const previousOverflow=document.documentElement.style.overflow
  document.documentElement.style.overflow='hidden'
  node?.showModal()
  return ()=>{node?.close();document.documentElement.style.overflow=previousOverflow;trigger?.focus()}
 },[])
 return <dialog ref={dialog} className="bo4-look-dialog" aria-label="Outfit details" onCancel={event=>{event.preventDefault();onDismiss()}}>{children}</dialog>
}
export default function PurchaseInsights({result,photos,onSelect,request,manualIds=[]}:{result:Analysis|null;photos:Record<string,Photo>;onSelect:(ids:string[])=>void;request:AnalyzeRequest|null;manualIds?:string[]}) {
 const [insightTab,setInsightTab]=useState("details")
 const assessment=result?.purchase_assessment
 const closest=result?.image_evidence?.exact_match_image_ids[0]||result?.redundancy.matches?.[0]?.product_id
 const [opened,setOpened]=useState<string|null>(null),[saved,setSaved]=useState<string[]>(()=>{try{return JSON.parse(localStorage.getItem("bo4_farah_saved_looks")||"[]")}catch{return []}})
 const [lookResults,setLookResults]=useState<Record<string,OutfitEvaluation>>({}),[testingLook,setTestingLook]=useState(''),[lookError,setLookError]=useState<{key:string;message:string}|null>(null)
 useEffect(()=>{setOpened(null)},[request])
 const lookFlight=useRef(false)
 const lookKey=(ids:string[])=>JSON.stringify([request?.candidate,ids.map(id=>request?.wardrobe?.find(i=>i.image_id===id)),request?.intended_occasion])
 const testLook=async(ids:string[])=>{
   if(!request||lookFlight.current)return
   const key=lookKey(ids),original=request
   onSelect(ids)
   if(lookResults[key])return
   lookFlight.current=true;setTestingLook(key);setLookError(null)
   try{const value=await evaluateOutfit(original,ids);if(requestRef.current===original)setLookResults(current=>({...current,[key]:value}))}
   catch(e){if(requestRef.current===original)setLookError({key,message:(e as Error).message})}
   finally{lookFlight.current=false;setTestingLook('')}
 }
 const evaluation=(ids:string[])=>{
   const key=lookKey(ids),value=lookResults[key]
   return <div className="bo4-look-evaluation" aria-live="polite" data-outfit-evaluation={value?.compatibility.status||'not_evaluated'}>
     {testingLook===key?<p role="status">Comparing this look…</p>:value?<><strong>{value.method==='trained'?'Your comparison is ready':'No comparison yet'}</strong><p>{value.method==='trained'?'Your piece was compared with the available alternatives in this look. The ranking is relative, not a guarantee of style.':'Add alternatives to compare your piece with this look.'}</p></>:null}
     {lookError?.key===key&&<p role="alert">{lookError.message}</p>}
   </div>
 }
 const [alternative,setAlternative]=useState<Upload|null>(null),[preview,setPreview]=useState(""),[price,setPrice]=useState(""),[category,setCategory]=useState(""),[attributes,setAttributes]=useState<ConfirmedAttributes>({}),[alternativeName,setAlternativeName]=useState('')
 const [alternativeBusy,setAlternativeBusy]=useState(false)
 const [categorySource,setCategorySource]=useState<"unknown"|"suggested"|"user_confirmed">("unknown")
 const [priority,setPriority]=useState("budget"),[comparison,setComparison]=useState<Comparison|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState("")
 const categoryManual=useRef(false)
 const comparedKey=useRef("")
 const epoch=useRef(0),comparisonFlight=useRef(false),requestRef=useRef(request);requestRef.current=request
 const clear=()=>{epoch.current++;setComparison(null);comparedKey.current="";setError("")}
 const upload=async(file?:File)=>{if(!file||alternativeBusy)return;clear();const version=epoch.current;setAlternativeBusy(true);setAlternative(null);setAlternativeName("");setPreview(old=>{if(old)URL.revokeObjectURL(old);return ""});setPrice("");setCategory("");categoryManual.current=false;setCategorySource("unknown");setAttributes({});try{validateFile(file);const data=await uploadImage(file);if(version!==epoch.current)return;setAlternative(data);try{const detection=await identifyImage(data.image_id);if(version!==epoch.current)return;if(!categoryManual.current){setCategory(detection.category||"");setAlternativeName(articleName(detection,detection.category||""));setCategorySource(detection.category?"suggested":"unknown")}}catch{/* Analysis retries local detection. */}if(version!==epoch.current)return;setPreview(old=>{if(old)URL.revokeObjectURL(old);return URL.createObjectURL(file)})}catch(e){if(version===epoch.current)setError((e as Error).message)}finally{setAlternativeBusy(false)}}
 const comparisonKey=()=>JSON.stringify([request,alternative?.image_id,category,attributes,price,alternativeName,priority])
 const compare=async()=>{if(!request||!alternative||comparisonFlight.current)return;clear();const version=epoch.current,original=request;comparisonFlight.current=true;setBusy(true);try{if(request.candidate.category&&category&&request.candidate.category!==category)throw new Error("Choose two pieces in the same category to compare.");if(price&&!/^\d+(\.\d{1,3})?$/.test(price))throw new Error("Enter a positive price with up to three decimal places.");const a={...request,provider:"local" as const,cloud_consent:false};const b={...a,candidate:{image_id:alternative.image_id,category:category||null,category_source:categorySource,confirmed_attributes:attributes},price:price||null,product_link:null,product_title:alternativeName||null};const response=await comparePurchases(a,b,priority);if(version===epoch.current&&requestRef.current===original){comparedKey.current=comparisonKey();setComparison(response);}}catch(e){if(version===epoch.current&&requestRef.current===original)setError((e as Error).message)}finally{comparisonFlight.current=false;setBusy(false)}}
 const shownComparison=request&&comparison&&comparedKey.current===comparisonKey()
 if(!result)return null
 return <section className="bo4-purchase-insights" id="bo4-shopping-details">
  <nav className="bo4-insight-navigation" aria-label="Explore your analysis">{[{key:"details",label:"What it adds"},{key:"looks",label:"Outfit ideas"},{key:"compare",label:"Compare purchases"}].map(tab=><button type="button" key={tab.key} aria-pressed={insightTab===tab.key} onClick={()=>setInsightTab(tab.key)}>{tab.label}{tab.key==='looks'&&!!assessment?.idea_count&&<span>{assessment.idea_count}</span>}</button>)}</nav>
  <section className="panel bo4-value" hidden={insightTab!=="details"}><div className="bo4-editorial-heading"><div><span className="eyebrow">THE DIFFERENCE IS IN THE DETAILS</span><h2>New perspective.<br/><em>Same wardrobe.</em></h2></div>{assessment&&<span className="bo4-count-label">{assessment.comparable_count} comparable piece{assessment.comparable_count===1?'':'s'}</span>}</div>
   {assessment&&<div className="bo4-value-layout"><div className="bo4-value-photos">{request&&photos[request.candidate.image_id]&&<GarmentCard image={photos[request.candidate.image_id].image} name={photos[request.candidate.image_id].label} tag="THE NEW PIECE"/>}{closest&&photos[closest]&&<GarmentCard image={photos[closest].image} name={photos[closest].label} tag="ALREADY YOURS"/>}{assessment.exact_image_ids.length>0&&<p className="bo4-photo-match">This photo is already in your wardrobe.</p>}</div><div className="bo4-value-details"><ComparisonFacts result={result} ownedId={closest||undefined}/><StyleDetails attributes={assessment.attributes}/>{assessment.category_status==="new_in_snapshot"&&<p className="bo4-value-note">No comparable piece was found among your wardrobe uploads.</p>}</div></div>}
  </section>
  <section className="panel bo4-looks" id="bo4-analysis" hidden={insightTab!=="looks"}><div className="bo4-editorial-heading"><div><span className="eyebrow">THE OUTFIT EDIT</span><h2>Wear it your way.</h2></div>{!!assessment?.idea_count&&<span className="bo4-count-label">{assessment.idea_count} outfit idea{assessment.idea_count===1?'':'s'}</span>}</div>
   <p>{assessment?.idea_count?`${assessment.idea_count} look${assessment.idea_count===1?"":"s"}.`:result?outfitEmptyMessage(result):"No looks yet."}</p>
   <div className="bo4-look-grid">{assessment?.outfit_ideas.map((idea,index)=>{const key=idea.image_ids.join("|");return <article className="bo4-look-card" key={key} data-model-reference={idea.method_reference}>
     <div className="bo4-look-heading"><h3><span>THE LOOK</span> {String(index+1).padStart(2,'0')}</h3><span className="bo4-method-badge">{idea.intended_occasion_label?`For ${fashionLabel(idea.intended_occasion_label)}`:"An idea to try"}</span></div>
     <div className="bo4-look-images">{idea.image_ids.map((id,n)=>{const p=photos[id]||{image:imageUrl(`/images/${id}`),label:idea.item_labels?.[n]||labels[idea.categories[n]||""]||"Piece"};return <GarmentCard key={id} image={p.image} name={p.label} category={labels[idea.categories[n]||""]} tag={n===0?"The new piece":undefined}/>})}</div>
     <button type="button" className="btn btn-outline" aria-expanded={opened===key} onClick={event=>{event.currentTarget.focus();setOpened(opened===key?null:key)}}>{opened===key?"Close look":"Explore this look"} <span aria-hidden="true">↗</span></button>
     {opened===key&&<LookDialog onDismiss={()=>setOpened(null)}><header><span className="eyebrow">YOUR LOOK, UP CLOSE</span><button type="button" className="bo4-dialog-close" aria-label="Close outfit details" onClick={()=>setOpened(null)}>Close <span aria-hidden="true">&times;</span></button></header><div className="bo4-look-images">{idea.image_ids.map((id,n)=>{const photo=photos[id]||{image:imageUrl(`/images/${id}`),label:idea.item_labels?.[n]||"Piece"};return <GarmentCard key={id} image={photo.image} name={photo.label} tag={n===0?"The new piece":undefined}/>})}</div><p>Your new piece with {idea.image_ids.length-1} wardrobe pieces{idea.intended_occasion_label?` for ${fashionLabel(idea.intended_occasion_label)}`:""}.</p><p className="bo4-look-limit">{idea.ranking_evaluated?"Alternatives were compared with these pieces. This is an idea to try, not a guarantee of style.":"An outfit idea. Its stylistic compatibility has not been evaluated."}</p>
       <button type="button" className="btn btn-primary" disabled={!!testingLook} onClick={()=>void testLook(idea.image_ids.slice(1))}>{testingLook===lookKey(idea.image_ids.slice(1))?"Working on it…":"Compare this look"}</button>
       {evaluation(idea.image_ids.slice(1))}
       <button type="button" className="btn btn-outline" onClick={()=>{try{const next=saved.includes(key)?saved.filter(x=>x!==key):[...saved,key];localStorage.setItem("bo4_farah_saved_looks",JSON.stringify(next));setSaved(next)}catch{setError("Saving unavailable.")}}}>{saved.includes(key)?"Remove saved look":"Save this look"}</button>
     </LookDialog>}
   </article>})}</div>
  </section>
  {!!request&&manualIds.length>0&&<section className="panel bo4-manual-outfit" hidden={insightTab!=="looks"}><span className="eyebrow">YOUR OWN TAKE</span><h2>Your look</h2>
    <div className="bo4-look-images">{[request.candidate.image_id,...manualIds].map(id=>{const p=photos[id]||{image:imageUrl(`/images/${id}`),label:"Piece"};return <figure key={id}><img src={p.image} alt={fashionLabel(p.label)}/><figcaption>{fashionLabel(p.label)}</figcaption></figure>})}</div>
    <p>Your other ideas stay saved while you explore this combination.</p>
    <button type="button" className="btn btn-primary" disabled={!!testingLook} onClick={()=>void testLook(manualIds)}>Compare this look</button>
    {evaluation(manualIds)}
  </section>}
  <section className="panel bo4-alternative bo4-shortlist-edit" hidden={insightTab!=="compare"} aria-label="Compare purchases">
   <header className="bo4-shortlist-heading"><div><span className="eyebrow">YOUR SHORTLIST</span><h2>Which one is yours?</h2></div></header>
   <div className="bo4-shortlist-preview">
    <article className="bo4-shortlist-piece bo4-shortlist-piece--anchor"><div className="bo4-shortlist-piece-top"><span className="eyebrow">01 / STARTING POINT</span><span className="bo4-shortlist-status">In your edit</span></div><div className="bo4-shortlist-piece-content"><div className="bo4-shortlist-photo">{request&&photos[request.candidate.image_id]?.image?<img src={photos[request.candidate.image_id].image} alt={request.product_title||"First piece"}/>:<span>Your first piece</span>}</div><div className="bo4-shortlist-piece-copy"><h3>{fashionLabel(request?.product_title||"Your first piece")}</h3><p>{labels[request?.candidate.category||""]||"Category not added"}</p><strong className="bo4-shortlist-price">{request?.price||"Price not added"} {request?.price?request.currency:""}</strong><small>From your current analysis</small></div></div></article>
    <article className={`bo4-shortlist-piece ${preview?'has-photo':'needs-photo'}`} aria-busy={alternativeBusy}><div className="bo4-shortlist-piece-top"><span className="eyebrow">02 / YOUR OTHER FAVOURITE</span>{preview&&<span className="bo4-shortlist-status">Ready to compare</span>}</div><div className="bo4-shortlist-piece-content"><label className="bo4-shortlist-photo bo4-shortlist-photo-picker" tabIndex={0} role="button" aria-label={preview?"Replace second piece photo":"Choose second piece photo"} onKeyDown={event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();event.currentTarget.querySelector('input')?.click()}}}>{preview?<img src={preview} alt={alternativeName||"Second piece"}/>:<span>{alternativeBusy?"Finding the details...":<>+<small>Add a photo</small></>}</span>}<input aria-label="Second piece photo" type="file" accept="image/jpeg,image/png,image/webp,.jfif" disabled={alternativeBusy} onChange={event=>{void upload(event.target.files?.[0]);event.target.value=""}}/>{preview&&<span className="bo4-shortlist-replace">Change photo</span>}</label><div className="bo4-shortlist-piece-copy"><h3>{alternativeName?fashionLabel(alternativeName):"What else caught your eye?"}</h3>{alternativeBusy?<p role="status">Reading your photo...</p>:!alternative?<p>Add your other option to get started.</p>:<><p>{labels[category]||"Choose its category below"}</p><label className="bo4-shortlist-price-input">Price / {request?.currency||"TND"}<input aria-label="Second piece price" placeholder="0.00" value={price} inputMode="decimal" onChange={event=>{clear();setPrice(event.target.value)}}/></label></>}</div></div>
    {alternative&&!alternativeBusy&&<div className="bo4-shortlist-piece-edit"><details className="bo4-shortlist-category" open={!category}><summary>Change category</summary><label>Category<select aria-label="Second piece category" value={category} onChange={event=>{clear();categoryManual.current=true;setCategory(event.target.value);setCategorySource("user_confirmed")}}><option value="">Choose a category</option>{Object.entries(labels).map(([key,value])=><option key={key} value={key}>{value}</option>)}</select></label></details><AttributeEditor value={attributes} onChange={value=>{clear();setAttributes(value)}}/></div>}</article>
   </div>
   {alternative&&!alternativeBusy&&<fieldset className="bo4-shortlist-priority-strip"><legend>What matters most?</legend>{[{value:"budget",title:"My budget"},{value:"novelty",title:"A different colour"},{value:"outfits",title:"More outfit options"},{value:"replacement",title:"Replacing a piece"}].map(option=><label className={priority===option.value?"is-selected":""} key={option.value}><input type="radio" name="bo4-comparison-priority" value={option.value} checked={priority===option.value} onChange={()=>{clear();setPriority(option.value)}}/>{option.title}</label>)}</fieldset>}
   <div className="bo4-shortlist-actions"><p>{alternativeBusy?"Preparing your second piece...":!alternative?"Add a second photo to start your comparison.":!price?"Add its price for a useful budget comparison.":"Your two picks are ready."}</p><button type="button" className="btn btn-primary" disabled={busy||alternativeBusy||!request||!alternative} onClick={compare}>{busy?"Comparing...":"Compare these pieces"}<span aria-hidden="true">&rarr;</span></button>{error&&<p role="alert">{error}</p>}</div>
   {shownComparison&&<div className="bo4-alternative-results" aria-live="polite"><h3>{comparison.verdict_status==="option_a"?"The first piece leads for your priority":comparison.verdict_status==="option_b"?"The second piece leads for your priority":comparison.verdict_status==="equivalent"?"No clear difference for your priority":"No clear winner yet"}</h3>{comparison.price_difference_a_minus_b!==null&&<p>{Number(comparison.price_difference_a_minus_b)===0?"Both pieces have the same declared price.":`The first piece costs ${Math.abs(Number(comparison.price_difference_a_minus_b))} ${request.currency} ${Number(comparison.price_difference_a_minus_b)>0?'more':'less'} than the second.`}</p>}<div className="bo4-shortlist-grid">{[comparison.a,comparison.b].map((item,index)=><div key={index}><GarmentCard image={index===0?photos[request.candidate.image_id]?.image||"":preview} name={index===0?request.product_title||"First piece":alternativeName||"Second piece"} tag={index===0?"OPTION 01":"OPTION 02"}/><dl><div><dt>Price</dt><dd>{item.budget.price??"Not added"} {item.budget.price_currency||request.currency}</dd></div><div><dt>After purchase</dt><dd>{shoppingSnapshot(item).budget}</dd></div><div><dt>Your wardrobe</dt><dd>{shoppingSnapshot(item).wardrobe}</dd></div><div><dt>Outfit possibilities</dt><dd>{shoppingSnapshot(item).outfits}</dd></div></dl></div>)}</div><p className="bo4-style-footnote">The same criteria are applied to both pieces. A relative outfit ranking is not a guarantee of style.</p></div>}
  </section>
 </section>
}
