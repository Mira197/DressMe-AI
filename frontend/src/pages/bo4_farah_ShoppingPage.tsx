import { useEffect, useRef, useState, type ComponentType, type ReactNode, type InputHTMLAttributes, type KeyboardEvent } from "react"
import { ChevronRight, ImagePlus, Search, Trash2, Sparkles, ArrowUpRight, Plus, Layers } from "lucide-react"
import PurchaseInsights, { AttributeEditor } from "../components/bo4_farah_PurchaseInsights"
import Overlay from "../components/bo4_farah_Overlay"
import AnalysisPanel from "../components/bo4_farah_AnalysisPanel"
import TypeAwareStudio from "../components/bo4_farah_TypeAwareStudio"
import { StyleTags } from "../components/bo4_farah_StyleDetails"
import GarmentCard from "../components/bo4_farah_GarmentCard"
import { fashionLabel } from "../services/bo4_farah_shopping_language"
import { analyze, importProductLink, ensureImageUpload, identifyImage, imageUrl, uploadImage, validateFile, MAX_WARDROBE_ITEMS, MAX_OUTFIT_ITEMS, type Analysis, type Recognition, type Upload, type ConfirmedAttributes, type AnalyzeRequest } from "../services/bo4_farah_shopping_api"
import { articleName, canAnalyzeProduct, emptyProduct, productReducer, type ProductAction, type ProductState } from "../services/bo4_farah_product_state"
import "./bo4_farah_ShoppingPage.css"

type ButtonProps = { children: ReactNode; onClick?: () => void; variant?: "primary" | "soft" | "outline" | "ghost"; className?: string; type?: "button" | "submit"; disabled?: boolean }
type Owned = { attributes?:ConfirmedAttributes; file: File; preview: string; category: string; upload?: Upload; recognition?: Recognition; categoryEdited?: boolean }
const categoryLabels: Record<string, string> = { tops:"Tops", bottoms:"Trousers & skirts", dresses:"Dresses", outerwear:"Jackets & coats", footwear:"Shoes", bags:"Bags", accessories:"Accessories" }
const wardrobeStorageKey = "bo4_farah_wardrobe_v1"
type StoredOwned = Omit<Owned, "file"> & { fileDataUrl:string }
const fileToDataUrl = (file:File) => new Promise<string>((resolve,reject) => {
  const reader = new FileReader()
  reader.onload = () => typeof reader.result === "string" ? resolve(reader.result) : reject(new Error("The image could not be saved on this device."))
  reader.onerror = () => reject(reader.error || new Error("This image could not be read."))
  reader.readAsDataURL(file)
})
const dataUrlToFile = (dataUrl:string, name:string) => {
  const [header, body] = dataUrl.split(",", 2)
  const mime = header.match(/data:(.*?);base64/)?.[1] || "image/jpeg"
  const binary = atob(body)
  const bytes = Uint8Array.from(binary, character => character.charCodeAt(0))
  return new File([bytes], name, { type:mime })
}
function Category({ value, onChange, disabled = false }: { value:string; onChange:(s:string)=>void; disabled?:boolean }) {
  return <select disabled={disabled} aria-label="Piece category" value={value} onChange={e=>onChange(e.target.value)}>
    <option value="">Choose a category</option>{Object.entries(categoryLabels).map(([key,label])=><option key={key} value={key}>{label}</option>)}
  </select>
}

export default function ShoppingPage({ wishlist, setWishlist, tryOn, notify, ui }: {
  wishlist:string[]; setWishlist:(x:string[])=>void; tryOn:(x:{name:string;image:string;details?:string})=>void; notify:(x:string)=>void;
  ui:{Button:ComponentType<ButtonProps>;Field:ComponentType<InputHTMLAttributes<HTMLInputElement>&{icon?:ReactNode}>;PageTitle:ComponentType<{eyebrow?:string;title:string;subtitle?:string;action?:ReactNode}>};
}) {
  const { Button, Field } = ui
  const [mode,setMode] = useState<"advisor"|"studio">("advisor")
  const [product,setProduct] = useState<ProductState>(emptyProduct)
  const productRef = useRef(product)
  const [owned,setOwned] = useState<Owned[]>([])
  const [outfitPreviews,setOutfitPreviews] = useState<string[]>([])
  const [occasion,setOccasion] = useState<AnalyzeRequest["intended_occasion"]>(null)
  const [outfitMode,setOutfitMode] = useState<"automatic"|"manual">("automatic")
  const [wardrobeFilter,setWardrobeFilter] = useState("all")
  const [wardrobeOpen,setWardrobeOpen]=useState(false)
  const [budget,setBudget] = useState("")
  const [budgetCurrency,setBudgetCurrency]=useState('TND')
  const [autonomousAgent,setAutonomousAgent] = useState(true)
  const [analyzedRequest,setAnalyzedRequest] = useState<AnalyzeRequest|null>(null)
  const [result,setResult] = useState<Analysis|null>(null), [loading,setLoading] = useState(false)
  const [error,setError] = useState("")
  const [addingOwned,setAddingOwned] = useState(false)
  const [importingLink,setImportingLink] = useState(false)
  const linkInFlight=useRef(false)
  const linkGeneration=useRef(0)
  const productInputRef = useRef<HTMLInputElement>(null), analysisInFlight = useRef(false)
  const wardrobeAdditionPending = useRef(false), ownedRef = useRef(owned), formVersion = useRef(0)
  const productBlobs = useRef(new Set<string>())
  ownedRef.current = owned
  useEffect(()=>{
    const saved=localStorage.getItem(wardrobeStorageKey)
    if(saved) {
      try {
        const stored=JSON.parse(saved) as StoredOwned[]
        setOwned(stored.map((item,index)=>({...item,file:dataUrlToFile(item.fileDataUrl,`bo4_farah_wardrobe_${index+1}.jpg`),preview:item.fileDataUrl})))
      } catch { localStorage.removeItem(wardrobeStorageKey) }
    }
  },[])
  useEffect(()=>{
    const persist=async()=>{
      const stored:StoredOwned[]=[]
      for(const item of owned) {
        if(!item.upload) continue
        stored.push({...item,fileDataUrl:item.preview.startsWith("data:")?item.preview:await fileToDataUrl(item.file)})
      }
      if(stored.length) localStorage.setItem(wardrobeStorageKey,JSON.stringify(stored))
      else localStorage.removeItem(wardrobeStorageKey)
    }
    void persist()
  },[owned])
  useEffect(()=>()=>{ ownedRef.current.forEach(i=>{if(i.preview.startsWith("blob:"))URL.revokeObjectURL(i.preview)}); productBlobs.current.forEach(url=>URL.revokeObjectURL(url)) },[])
  const invalidate = () => { formVersion.current++; setResult(null); setAnalyzedRequest(null) }
  const updateProduct = (action:ProductAction) => {
    const next=productReducer(productRef.current,action)
    if (next === productRef.current) return
    if (["url","image","remove","keep_previous","cancel_link"].includes(action.type)) {
      linkGeneration.current++;linkInFlight.current=false;setImportingLink(false)
    }
    productRef.current=next; setProduct(next); invalidate(); setError("")
    if (["url","image","remove","keep_previous","cancel_link"].includes(action.type)) { setOutfitPreviews([]);setOutfitMode("automatic") }
  }
  const changeOwned = (next:Owned[]) => { setOwned(next); invalidate() }
  const toggleOutfit = (preview:string) => {
    if (!outfitPreviews.includes(preview) && outfitPreviews.length >= MAX_OUTFIT_ITEMS) {
      setError(`A look can contain up to ${MAX_OUTFIT_ITEMS} pieces from your wardrobe.`)
      return
    }
    setOutfitPreviews(current=>current.includes(preview)?current.filter(p=>p!==preview):[...current,preview]); invalidate()
  }
  const openProductPicker = () => productInputRef.current?.click()
  const productPickerKeyDown = (e:KeyboardEvent<HTMLElement>) => { if (e.key==="Enter" || e.key===" ") { e.preventDefault(); openProductPicker() } }
  const selectProduct = async (file?:File) => {
    if (!file) return
    try { validateFile(file) } catch(e) { setError((e as Error).message); return }
    const preview=URL.createObjectURL(file); productBlobs.current.add(preview)
    updateProduct({type:"image",file,preview})
    const epoch=productRef.current.imageEpoch
    let stored=false
    try {
      const upload=await uploadImage(file)
      stored=true
      if (epoch!==productRef.current.imageEpoch) return
      updateProduct({type:"uploaded",epoch,upload})
      const value=await identifyImage(upload.image_id)
      updateProduct({type:"identified",epoch,value})
    } catch(e) {
      updateProduct({type:"identification_failed",epoch})
      if (!stored && epoch===productRef.current.imageEpoch) setError((e as Error).message)
    }
  }
  const importFromLink = async () => {
    if(linkInFlight.current || loading || !productRef.current.url.trim() || productRef.current.linkStatus==='invalid')return
    linkInFlight.current=true;setImportingLink(true);setError('')
    const generation=++linkGeneration.current
    const revision=productRef.current.revision
    try {
      const imported=await importProductLink(productRef.current.url.trim())
      if(productRef.current.revision!==revision)return
      const preview=URL.createObjectURL(imported.file);productBlobs.current.add(preview)
      updateProduct({type:'imported',file:imported.file,preview,upload:imported.upload,
        title:imported.title||'',price:imported.currency?imported.price||'':'',currency:imported.currency||'TND',category:imported.category})
      const epoch=productRef.current.imageEpoch
      try {updateProduct({type:'identified',epoch,value:await identifyImage(imported.upload.image_id)})}
      catch {updateProduct({type:'identification_failed',epoch})}
    } catch(e) {
      if(productRef.current.revision===revision){updateProduct({type:'unsupported_link'});setError((e as Error).message)}
    } finally {if(generation===linkGeneration.current){linkInFlight.current=false;setImportingLink(false)}}
  }
  useEffect(()=>{
    if(loading || importingLink || product.file || product.linkStatus!=='typed')return
    const timer=window.setTimeout(()=>void importFromLink(),700)
    return ()=>window.clearTimeout(timer)
  },[product.url,product.linkStatus,product.file,loading,importingLink])
  const addOwned = async (files:FileList|null) => {
    if (!files || wardrobeAdditionPending.current) return
    wardrobeAdditionPending.current=true; setAddingOwned(true)
    try {
      const additions=Array.from(files); additions.forEach(validateFile)
      const fingerprint=async(f:File)=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",await f.arrayBuffer()))).map(b=>b.toString(16).padStart(2,"0")).join("")
      const known=new Set(await Promise.all(ownedRef.current.map(i=>fingerprint(i.file))))
      const unique:File[]=[]
      for (const f of additions) { const hash=await fingerprint(f); if (!known.has(hash)) { known.add(hash); unique.push(f) } }
      if (unique.length+ownedRef.current.length>MAX_WARDROBE_ITEMS) throw new Error(`Your wardrobe can hold up to ${MAX_WARDROBE_ITEMS} photos.`)
      if (unique.length!==additions.length) setError("This photo is already in your wardrobe. It was not added twice.")
      const entries:Owned[]=unique.map(file=>({file,preview:URL.createObjectURL(file),category:""}))
      setOwned(current=>[...current,...entries]); invalidate()
      for (const entry of entries) {
        try {
          const upload=await uploadImage(entry.file)
          setOwned(current=>current.map(i=>i.preview===entry.preview?{...i,upload}:i))
          const suggestion=await identifyImage(upload.image_id)
          setOwned(current=>current.map(i=>i.preview===entry.preview?{...i,recognition:suggestion,category:i.categoryEdited?i.category:suggestion.category||""}:i))
        } catch { /* Manual category and retry during analysis stay available. */ }
      }
    } catch(e) { setError((e as Error).message) }
    finally { wardrobeAdditionPending.current=false; setAddingOwned(false) }
  }
  const evaluate = async () => {
    if (analysisInFlight.current || linkInFlight.current || addingOwned || productRef.current.identifying) return
    const draft=productRef.current
    if (!draft.file || !canAnalyzeProduct(draft)) { setError("Add a valid photo and choose a category before analysing."); return }
    if ([draft.price,budget].some(v=>v&&!/^\d+(\.\d{1,3})?$/.test(v))) { setError("Enter positive amounts with up to three decimal places."); return }
    analysisInFlight.current=true
    const version=formVersion.current
    setLoading(true); setError(""); setResult(null)
    try {
      const candidate=await ensureImageUpload(draft.file,draft.upload)
      if (version!==formVersion.current) return
      if (draft.upload?.image_id!==candidate.image_id) { productRef.current={...productRef.current,upload:candidate}; setProduct(productRef.current) }
      const items:Owned[]=[]
      for (const item of owned) {
        const upload=await ensureImageUpload(item.file,item.upload)
        items.push({...item,upload})
        setOwned(current=>current.map(i=>i.preview===item.preview?{...i,upload}:i))
      }
      if (version!==formVersion.current) return
      const payload:AnalyzeRequest={
        candidate:{image_id:candidate.image_id,category:draft.category||null,category_source:draft.categorySource,confirmed_attributes:draft.attributes},
        wardrobe:items.length?items.map(i=>({image_id:i.upload!.image_id,category:i.category||null,confirmed_attributes:i.attributes,category_source:i.categoryEdited?"user_confirmed":"suggested"})):null,
        outfit_context:outfitMode==="manual"&&outfitPreviews.length?items.filter(i=>outfitPreviews.includes(i.preview)).map(i=>({image_id:i.upload!.image_id,category:i.category||null})):null,
        intended_occasion:occasion,price:draft.price||null,budget:budget||null,currency:draft.currency,budget_currency:budgetCurrency,product_link:draft.url.trim()||null,
        product_confirmation:true,product_title:draft.title||null,
        intent:"Évaluer uniquement le produit et les images personnels explicitement confirmés. Distinguer les possessions et les vêtements choisis pour la tenue.",
        provider:autonomousAgent?"groq":"local",cloud_consent:autonomousAgent
      }
      const response=await analyze(payload)
      if (version!==formVersion.current) return
      if (response.candidate_source && (response.candidate_source.image_id!==candidate.image_id || response.candidate_source.image_sha256!==candidate.sha256)) throw new Error("This result belongs to a different photo. Run your analysis again.")
      setResult(response); setAnalyzedRequest(payload)
    } catch(e) { if(version===formVersion.current) { setError((e as Error).message) } }
    finally { analysisInFlight.current=false;setLoading(false) }
  }
  const selectedOutfit=outfitMode==="manual"?owned.filter(i=>outfitPreviews.includes(i.preview)):[]
  const duplicateCategories=Object.entries(selectedOutfit.reduce<Record<string,number>>((counts,i)=>{if(i.category)counts[i.category]=(counts[i.category]||0)+1;return counts},{})).filter(([,count])=>count>1)
  const {file,preview,upload,category,recognition,price,url}=product
  const ready=canAnalyzeProduct(product)
  const saveId=upload?.image_id||""
  return <div className={`page bo4-shopping bo4-shopping-${mode}`}>
    <header className="bo4-fashion-hero"><div className="bo4-hero-copy"><span className="eyebrow">DRESSME / THE SHOPPING EDIT</span><h1>The next piece.<br/><em>The right choice.</em></h1></div><button type="button" className="bo4-hero-wardrobe" disabled={loading} onClick={()=>{if(mode==="studio")setOutfitMode("manual");setWardrobeOpen(true)}}><span className="bo4-hero-orbit" aria-hidden="true"><Layers strokeWidth={1}/></span><span className="bo4-hero-count">{String(owned.length).padStart(2,'0')}</span><span className="bo4-hero-caption">pieces in your wardrobe</span><span className="bo4-hero-link">{mode==="studio"?"Select pieces":"Explore your collection"} <ArrowUpRight size={17}/></span></button></header>
    <nav className="sample-switch" aria-label="Shopping spaces"><button type="button" disabled={loading} className={mode==="advisor"?"active":""} onClick={()=>setMode("advisor")}>Shopping advisor</button><button type="button" disabled={loading} className={mode==="studio"?"active":""} onClick={()=>setMode("studio")}>Outfit studio</button></nav>
    <div hidden={mode!=="studio"}><TypeAwareStudio owned={owned} selectedPreviews={outfitPreviews}/></div>
    <div hidden={mode!=="advisor"}>
      <div className="shopping-search"><Field icon={<Search/>} value={url} onChange={event=>updateProduct({type:"url",value:event.target.value})} onKeyDown={event=>{if(event.key==="Enter"){event.preventDefault();void importFromLink()}}} placeholder="Paste a product or image link" aria-label="Product link"/><label className="icon-upload" title="Upload a product photo" role="button" tabIndex={0} onKeyDown={productPickerKeyDown}><ImagePlus/><input ref={productInputRef} type="file" accept="image/jpeg,image/png,image/webp,.jfif" onChange={e=>{void selectProduct(e.target.files?.[0]);e.target.value=""}}/></label><Button disabled={loading||importingLink||addingOwned||product.identifying||!ready} onClick={evaluate}>{loading?"Working on it…":"Get my shopping advice"}<ChevronRight/></Button></div>
      <details className="bo4-advice-preferences"><summary>Advice preferences</summary><div className="bo4-agent-toggle-bar">
        <label className="bo4-agent-toggle-label" title="Allow online advice using shopping details. Your photos are not sent.">
          <input type="checkbox" checked={autonomousAgent} onChange={e=>setAutonomousAgent(e.target.checked)} disabled={loading}/>
          <Sparkles className="bo4-icon-sparkle" size={16}/>
          <span>Include online advice</span>
        </label>
      </div><p>Only shopping details are shared. Your photos stay private.</p></details>
      {url&&<section className="bo4-source-status" aria-live="polite" data-link-state={product.linkStatus}>
        <span role="status">{importingLink?'Finding your product photo…':product.linkStatus==='imported'?'Photo imported · details from the linked page':product.linkStatus==="invalid"?'Enter a valid product link.':product.linkStatus==='typed'?'Opening your link…':''}</span>
        {file&&upload&&category&&product.linkStatus!=="invalid"&&!product.confirmed&&<button type="button" className="btn btn-primary bo4-link-association" disabled={product.identifying} onClick={()=>updateProduct({type:"confirm"})}>Use this photo for this link</button>}
        <button type="button" className="btn btn-ghost" aria-label="Remove product link" onClick={()=>updateProduct({type:"cancel_link"})}>×</button>
      </section>}
      {error&&<div role="alert" className="bo4-status"><p>{error}</p></div>}
      {loading&&<div className="bo4-loading-modal" role="status" aria-live="polite" aria-busy="true"><div className="bo4-loading-card"><span className="bo4-loading-spinner" aria-hidden="true"/><strong>One moment</strong><p>Considering your piece and wardrobe.</p></div></div>}
      <div className="shopping-layout">
        <section className="product-showcase panel">
          <div className="product-photo bo4-product-picker" role="button" tabIndex={0} aria-label="Upload or replace your product photo" onClick={openProductPicker} onKeyDown={productPickerKeyDown}>
            {preview?<img src={preview} alt="Your selected piece"/>:<div className="bo4-image-placeholder"><ImagePlus/><p>Meet your next favourite.</p><small>JPG, PNG or WEBP · up to 8 MB</small></div>}
            <span>{preview?"Change photo":"Upload a photo"}</span>
          </div>
          <div className="product-copy">
            <div className="bo4-product-heading"><div><span className="eyebrow">THE PIECE YOU HAVE IN MIND</span><h2>{fashionLabel(product.title||"Your next favourite")}</h2></div>{file&&<button type="button" className="icon-button" aria-label="Remove product photo" onClick={()=>updateProduct({type:"remove"})}><Trash2/></button>}</div>
            {product.identifying?<p role="status">Getting to know your piece…</p>:!recognition?.item_label&&file&&<p>{product.recognitionUnavailable?"We couldn’t identify the category. Choose one to continue.":"Add the details you know."}</p>}
            {recognition?.detected_attributes?.values&&Object.values(recognition.detected_attributes.values).some(Boolean)&&<><StyleTags values={recognition.detected_attributes.values}/><small className="bo4-visual-note">{recognition.identity_source==='product_page'?'Details from the product page and photo':'Estimated from your photo'}</small></>}

            <div className="product-points">
              <div className="bo4-detected-fact"><span>Category</span><strong>{categoryLabels[category]||"Choose a category"}</strong></div>

              <label>Item price · {product.currency}<input aria-label="Item price" type="text" inputMode="decimal" value={price} onChange={e=>updateProduct({type:"price",value:e.target.value})} placeholder="Ex. 150"/>{product.linkStatus==='imported'&&<small>Price listed on the product page</small>}</label>

            </div>
            <label className="bo4-budget-field">Your budget · {budgetCurrency}<input aria-label="Available budget" type="text" inputMode="decimal" value={budget} onChange={e=>{setBudget(e.target.value);invalidate()}} placeholder="Ex. 500"/></label>


            {price&&budget&&product.currency!==budgetCurrency&&<p role="status" className="bo4-visual-note">The price is in {product.currency}, your budget in {budgetCurrency}. Choose the same currency to compare them. No conversion is applied.</p>}
          <label>What’s the occasion?<select aria-label="Preferred occasion" value={occasion||""} onChange={e=>{setOccasion((e.target.value||null) as AnalyzeRequest["intended_occasion"]);invalidate()}}><option value="">Any occasion</option><option value="everyday">Everyday</option><option value="casual">Casual</option><option value="sport">Sport</option><option value="experimental_streetwear">Experimental streetwear</option><option value="work">Work</option><option value="formal">Dressy</option><option value="weekend">Weekend</option><option value="other">Other</option></select></label>
            <label className="bo4-money-currency">Budget currency<select aria-label="Budget currency" value={budgetCurrency} onChange={e=>{setBudgetCurrency(e.target.value);invalidate()}}>{Array.from(new Set(['TND','USD','EUR','GBP','CAD','AUD',product.currency])).map(c=><option key={c} value={c}>{c}</option>)}</select></label>            <AttributeEditor value={product.attributes} onChange={value=>updateProduct({type:"attributes",value})}/>
            <details className="bo4-piece-details" open={!!file&&!category}><summary>Change category</summary><Category value={category} onChange={value=>updateProduct({type:"category",value})}/></details>
          </div>
        </section>
        <AnalysisPanel canSave={ready&&!!upload} references={Object.fromEntries([...(upload?[[upload.image_id,{label:product.title||"Your new piece",image:preview}]]:[]),...owned.filter(i=>i.upload).map(i=>[i.upload!.image_id,{label:i.recognition?.fine_item_label||i.recognition?.item_label||"Wardrobe piece",image:i.preview}])])} result={result} image={preview} saved={!!saveId&&wishlist.includes(saveId)}
          onSave={()=>{if(!ready||!saveId)return;setWishlist(wishlist.includes(saveId)?wishlist.filter(id=>id!==saveId):[...wishlist,saveId]);notify("Wishlist updated on this device")}}
          onTryOn={()=>{notify("Try-on preview is separate from shopping advice");tryOn({name:product.title||"Your piece",image:upload?imageUrl(upload.image_url):preview,details:"Your uploaded photo"})}}/>
      </div>
    </div>
      <Overlay open={wardrobeOpen} onClose={()=>setWardrobeOpen(false)} title="Your wardrobe" variant="drawer"><div className="shopping-bottom">
        <section className="panel compatible bo4-wardrobe-drawer">
        <section>
          <div className="section-head"><div><p>Add, edit or remove your pieces here.</p></div><label className="upload-btn"><ImagePlus/> Add pieces<input disabled={addingOwned} type="file" multiple accept="image/jpeg,image/png,image/webp,.jfif" onChange={e=>{void addOwned(e.target.files);e.target.value=""}}/></label></div>
          <div className="bo4-outfit-modes" role="group" aria-label="Outfit options"><button type="button" className="btn btn-outline" aria-pressed={outfitMode==="automatic"} onClick={()=>{setOutfitMode("automatic");setOutfitPreviews([]);invalidate()}}>Style it for me</button><button type="button" className="btn btn-outline" aria-pressed={outfitMode==="manual"} onClick={()=>{setOutfitMode("manual");invalidate()}}>Build my own look</button></div>
          <nav className="bo4-wardrobe-filters" aria-label="Filter wardrobe"><button type="button" aria-pressed={wardrobeFilter==="all"} onClick={()=>setWardrobeFilter("all")}>All pieces <span>{owned.length}</span></button>{Object.entries(categoryLabels).filter(([key])=>owned.some(i=>i.category===key)).map(([key,label])=><button type="button" key={key} aria-pressed={wardrobeFilter===key} onClick={()=>setWardrobeFilter(key)}>{label} <span>{owned.filter(i=>i.category===key).length}</span></button>)}</nav>
          <div className="bo4-owned-grid">{owned.length?owned.map((item,index)=>wardrobeFilter!=="all"&&wardrobeFilter!==item.category?null:<GarmentCard className="bo4-owned-item" key={item.preview} image={item.preview} name={item.recognition?articleName(item.recognition,item.category,item.attributes):`Piece ${index+1}`} category={categoryLabels[item.category]} index={index} tag={outfitPreviews.includes(item.preview)?"In your look":undefined} selected={outfitPreviews.includes(item.preview)} onSelect={outfitMode==="manual"?()=>toggleOutfit(item.preview):undefined} onRemove={()=>{if(owned.filter(i=>i.category===wardrobeFilter).length<=1)setWardrobeFilter("all");URL.revokeObjectURL(item.preview);changeOwned(owned.filter((_,i)=>i!==index));setOutfitPreviews(current=>current.filter(p=>p!==item.preview))}}>
            <details className="bo4-piece-details"><summary>Edit piece</summary><Category value={item.category} onChange={value=>changeOwned(owned.map((x,i)=>i===index?{...x,category:value,categoryEdited:true}:x))}/><AttributeEditor value={item.attributes||{}} onChange={value=>changeOwned(owned.map((x,i)=>i===index?{...x,attributes:value}:x))}/></details>
            {outfitMode==="manual"&&<button type="button" className="bo4-outfit-toggle" aria-pressed={outfitPreviews.includes(item.preview)} onClick={()=>toggleOutfit(item.preview)}>{outfitPreviews.includes(item.preview)?"Remove from look":"Add to my look"}<Plus size={14}/></button>}
          </GarmentCard>):<div className="bo4-empty-wardrobe"><Layers size={40} strokeWidth={1}/><h3>Make it yours.</h3><p>Start with the pieces you reach for most. Your wardrobe will bring every shopping decision into focus.</p><label className="upload-btn">Add your first pieces <Plus size={16}/><input disabled={addingOwned} type="file" multiple accept="image/jpeg,image/png,image/webp,.jfif" onChange={e=>{void addOwned(e.target.files);e.target.value=""}}/></label></div>}</div>
          {outfitMode==="manual"&&<div className="bo4-outfit-summary"><div className="bo4-outfit-summary-head"><div><strong>{selectedOutfit.length?`${selectedOutfit.length} pieces in your look`:"Make it your own"}</strong><p>{selectedOutfit.length?"Ready to use in the studio.":"Select the pieces you would like to compare."}</p></div><button type="button" className="btn btn-primary" onClick={()=>setWardrobeOpen(false)} disabled={!selectedOutfit.length}>Use selected pieces</button></div>
          {duplicateCategories.length>0&&<p role="status">You have selected more than one piece in a category ({duplicateCategories.map(([c])=>categoryLabels[c]).join(", ")}). Keep them if this is the look you have in mind.</p>}</div>}
        </section>
        </section>
      </div></Overlay>
      <div hidden={mode!=="advisor"}>
      <PurchaseInsights result={result} request={analyzedRequest} photos={Object.fromEntries([...(upload?[[upload.image_id,{label:product.title||"Article",image:preview}]]:[]),...owned.filter(i=>i.upload).map(i=>[i.upload!.image_id,{label:i.recognition?.fine_item_label||i.recognition?.item_label||"Your piece",image:i.preview}])])} onSelect={ids=>{setOutfitMode("manual");setOutfitPreviews(owned.filter(i=>i.upload&&ids.includes(i.upload.image_id)).map(i=>i.preview))}}/>
      </div>

  </div>
}
