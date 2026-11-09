import { Plus, ArrowUpRight } from "lucide-react"
import GarmentCard from "./bo4_farah_GarmentCard"
import { useEffect, useMemo, useRef, useState } from "react"
import { articleName } from "../services/bo4_farah_product_state"
import { fashionLabel } from "../services/bo4_farah_shopping_language"
import { ensureImageUpload, identifyImage, rankTypeAwareStudio, uploadImage, validateFile, type Recognition, type TypeAwareStudioResult, type Upload } from "../services/bo4_farah_shopping_api"

type StudioItem={file?:File;upload:Upload;preview:string;category:string;recognition?:Recognition}
type ExistingItem={file?:File;upload?:Upload;preview:string;category:string;recognition?:Recognition}
const labels:Record<string,string>={tops:"Top",bottoms:"Trousers or skirt",dresses:"Dress",outerwear:"Jacket or coat",footwear:"Shoes",bags:"Bag",accessories:"Accessory"}

export default function TypeAwareStudio({owned,selectedPreviews}:{owned:ExistingItem[];selectedPreviews:string[]}) {
  const importing=useRef(false)
  const [importingImage,setImportingImage]=useState(false)
  const [context,setContext]=useState<string[]>([])
  const [temporaryContext,setTemporaryContext]=useState<StudioItem[]>([])
  const [candidates,setCandidates]=useState<StudioItem[]>([])
  const [result,setResult]=useState<TypeAwareStudioResult|null>(null)
  const [busy,setBusy]=useState(false),[error,setError]=useState("")
  const resultRef=useRef<HTMLDivElement>(null)
  const resultDialog=useRef<HTMLDialogElement>(null)
  const [resultsOpen,setResultsOpen]=useState(false)
  const renewed=useRef<Record<string,Upload>>({})
  const available=useMemo(()=>owned.filter(item=>item.upload&&selectedPreviews.includes(item.preview)),[owned,selectedPreviews])
  useEffect(()=>{
    const selectedIds=available.map(item=>item.upload!.image_id)
    setContext(current=>Array.from(new Set([...selectedIds,...current.filter(id=>temporaryContext.some(item=>item.upload.image_id===id))])))
  },[available,temporaryContext,selectedPreviews])
  const byId=(requested:string)=>{const id=Object.keys(renewed.current).find(key=>renewed.current[key].image_id===requested)||requested;return available.find(item=>item.upload?.image_id===id)||temporaryContext.find(item=>item.upload.image_id===id)||candidates.find(item=>item.upload.image_id===id)}
  const categoryOf=(item:ExistingItem|StudioItem)=>item.category
  const nameOf=(item:ExistingItem|StudioItem)=>{
    const category=categoryOf(item)
    const name=fashionLabel(articleName(item.recognition||null,category))
    return name.charAt(0).toLocaleUpperCase("fr")+name.slice(1)
  }
  const addCandidate=async(file?:File)=>{
    if(!file||importing.current)return
    if(candidates.length>=4){setError("All four slots are filled. Remove a piece to replace it.");return}
    importing.current=true;setImportingImage(true);setError("")
    try{validateFile(file);const upload=await uploadImage(file);let recognition:Recognition|undefined
      try{recognition=await identifyImage(upload.image_id)}catch{setError("Photo added. Choose a category in the card to continue.")}
      setCandidates(current=>[...current,{file,upload,preview:URL.createObjectURL(file),category:recognition?.category||"",recognition}]);setResult(null)
    }catch(e){setError((e as Error).message)}finally{importing.current=false;setImportingImage(false)}
  }
  const addOwnedCandidate=(item:ExistingItem)=>{
    if(!item.upload||candidates.length>=4||candidates.some(candidate=>candidate.upload.image_id===item.upload?.image_id))return
    const upload=item.upload
    setCandidates(current=>[...current,{file:item.file,upload,preview:item.preview,category:categoryOf(item)||"",recognition:item.recognition}])
    setResult(null)
  }
  const removeCandidate=(id:string)=>{setCandidates(current=>current.filter(item=>item.upload.image_id!==id));setResult(null)}
  const addContext=async(file?:File)=>{
    if(!file||importing.current)return
    if(context.length>=12){setError("Your look already has 12 pieces. Remove one before adding another.");return}
    importing.current=true;setImportingImage(true);setError("")
    try{validateFile(file);const upload=await uploadImage(file);let recognition:Recognition|undefined
      try{recognition=await identifyImage(upload.image_id)}catch{setError("Photo added. Choose its category before comparing.")}
      setTemporaryContext(current=>[...current,{file,upload,preview:URL.createObjectURL(file),category:recognition?.category||"",recognition}])
      setContext(current=>[...current,upload.image_id]);setResult(null)
    }catch(e){setError((e as Error).message)}finally{importing.current=false;setImportingImage(false)}
  }
  const toggleContext=(id:string)=>{if(candidates.some(item=>item.upload.image_id===id)){setError("This piece is already an option. Remove it from the options to add it to your look.");return}setContext(current=>current.includes(id)?current.filter(value=>value!==id):current.length>=12?current:[...current,id]);setResult(null)}
  const addDroppedItem=(id:string,target:"context"|"candidate")=>{
    const item=byId(id)
    if(!item?.upload)return
    if(target==="candidate"){
      if(context.includes(id)){setError("Remove this piece from your look before comparing it as an option.");return}
      addOwnedCandidate(item)
    }
    else if(!context.includes(id))toggleContext(id)
  }
  const allowDrop=(event:React.DragEvent)=>{event.preventDefault();event.dataTransfer.dropEffect="copy"}
  const handleDrop=(event:React.DragEvent,target:"context"|"candidate")=>{
    event.preventDefault()
    const id=event.dataTransfer.getData("text/bo4-image-id")
    if(id)addDroppedItem(id,target)
    else if(event.dataTransfer.files.length){
      const file=event.dataTransfer.files[0]
      void (target==="context"?addContext(file):addCandidate(file))
    }
  }
  const dragProps=(id:string)=>({draggable:true,onDragStart:(event:React.DragEvent)=>event.dataTransfer.setData("text/bo4-image-id",id)})
  const resultLabel=(row:TypeAwareStudioResult["ranking"][number],ranking:TypeAwareStudioResult["ranking"])=>{
    if(row.rank===1)return {title:"Best match",tone:"best",detail:"Highest compatibility for this selected look."}
    const lead=ranking[0]?.score??row.score
    const spread=Math.abs(lead-row.score)
    const range=Math.abs((ranking[0]?.score??row.score)-(ranking[ranking.length-1]?.score??row.score))
    if(range===0||spread<=range*.15)return {title:"Close alternative",tone:"close",detail:"Very close to the leading option."}
    if(row.rank===ranking.length&&spread>=range*.5)return {title:"Not recommended",tone:"low",detail:"Clearly behind the stronger options for this look."}
    return {title:"Lower fit",tone:"low",detail:"Ranks below the stronger options for this look."}
  }
  const compare=async()=>{
    if(blockingReasons.length>0){setError(`Before comparing: ${blockingReasons.join(" ")}`);return}
    const selected=context.map(id=>{const item=byId(id);return item?.upload?{image_id:item.upload.image_id,category:categoryOf(item)||null}:null}).filter(Boolean) as {image_id:string;category:string|null}[]
    const choices=candidates.map(item=>({image_id:item.upload.image_id,category:item.category||null}))
    setBusy(true);setError("")
    try{
      const refresh=async(item:{image_id:string;category:string|null})=>{
        const local=byId(item.image_id)
        if(!local?.file)return item
        const upload=await ensureImageUpload(local.file,renewed.current[item.image_id]||local.upload)
        renewed.current[item.image_id]=upload
        return {...item,image_id:upload.image_id}
      }
      const freshContext=await Promise.all(selected.map(refresh))
        const freshChoices=await Promise.all(choices.map(refresh))
      setResult(await rankTypeAwareStudio(freshContext,freshChoices))
    }catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  useEffect(()=>{
    const node=resultDialog.current
    if(!result||!node)return
    setResultsOpen(true)
    if(!node.open)node.showModal()
    return ()=>{if(node.open)node.close()}
  },[result])
  const selectedItems=context.map(id=>byId(id)).filter(Boolean)
  const missingContextCategories=selectedItems.some(item=>!item||!categoryOf(item))
  const missingCandidateCategories=candidates.some(item=>!item.category)
  const blockingReasons=[
    context.length<1?"Select at least one piece.":"",
    candidates.length!==4?`Add ${4-candidates.length} more option${4-candidates.length===1?"":"s"}.`:"",
    missingContextCategories?"Complete wardrobe categories first.":"",
    missingCandidateCategories?"Add options with recognized categories.":""
  ].filter(Boolean)
  return <section className="panel bo4-type-aware-studio" aria-label="Outfit studio">
    <div className="bo4-studio-section"><div className="bo4-studio-section-title"><h3><span>LOOK</span> Selected wardrobe</h3><span>{context.length} piece{context.length===1?"":"s"}</span></div>
      <div className="bo4-studio-grid bo4-studio-context-grid" onDragOver={allowDrop} onDrop={event=>handleDrop(event,"context")}>{[...available,...temporaryContext].filter(item=>context.includes(item.upload!.image_id)).map((item,index)=>{const id=item.upload!.image_id;return <div key={id} {...dragProps(id)}><GarmentCard className="bo4-studio-item" image={item.preview} name={nameOf(item)} category={labels[categoryOf(item)]||"Choose category"} selected={context.includes(id)} onSelect={()=>toggleContext(id)} onRemove={()=>toggleContext(id)} index={index}/></div>})}{context.length===0&&<div className="bo4-studio-empty"><strong>Select your wardrobe pieces.</strong><span>Use Select pieces above.</span></div>}</div>
    </div>
    <div className="bo4-studio-section"><div className="bo4-studio-section-title"><h3><span>02</span> Try the alternatives</h3><div className="bo4-slot-progress" aria-label={`${candidates.length} of 4 options added`}>{[0,1,2,3].map(n=><span key={n} className={n<candidates.length?"filled":""}/>)}</div></div>
      <div className="bo4-studio-grid" onDragOver={allowDrop} onDrop={event=>handleDrop(event,"candidate")}>{candidates.map((item,index)=><GarmentCard className="bo4-studio-item" key={item.upload.image_id} image={item.preview} name={nameOf(item)} category={labels[item.category]||"Unclassified"} index={index} onRemove={()=>removeCandidate(item.upload.image_id)}/>)}{candidates.length<4&&<label className="upload-btn bo4-upload-tile" tabIndex={0} onKeyDown={event=>{if(event.key==="Enter"||event.key===" "){event.preventDefault();event.currentTarget.querySelector("input")?.click()}}}><Plus size={24} strokeWidth={1}/><strong>Add option</strong><small>{4-candidates.length} remaining</small><input disabled={importingImage||busy} type="file" accept="image/jpeg,image/png,image/webp,.jfif" onChange={e=>{void addCandidate(e.target.files?.[0]);e.target.value=""}}/></label>}</div>
    </div>
    <div className="bo4-studio-action"><button type="button" className="btn btn-primary" disabled={busy||importingImage} onClick={()=>void compare()}>{busy?"Comparing your pieces…":"Find my strongest option"}<ArrowUpRight size={18}/></button>{blockingReasons.length>0&&<p className="bo4-studio-readiness" role="status">{blockingReasons.join(" ")}</p>}</div>
    {importingImage&&<p role="status">Adding your piece…</p>}{error&&<p role="alert" className="bo4-status">{error}</p>}
    {result&&<><button type="button" className="bo4-results-trigger" onClick={()=>{setResultsOpen(true);if(resultDialog.current&&!resultDialog.current.open)resultDialog.current.showModal()}}>View results <ArrowUpRight size={16}/></button><dialog ref={resultDialog} className="bo4-studio-results-dialog" aria-labelledby="bo4-results-title" onCancel={event=>{event.preventDefault();setResultsOpen(false)}}><div ref={resultRef} className="bo4-studio-result" aria-live="polite"><header className="bo4-results-dialog-header"><div><span className="eyebrow">RESULT</span><h3 id="bo4-results-title">Best match.</h3></div><button type="button" className="bo4-dialog-close" onClick={()=>{setResultsOpen(false);resultDialog.current?.close()}}>Close <span aria-hidden="true">&times;</span></button></header><div className="bo4-studio-ranking">{result.ranking.map(row=>{const item=byId(row.image_id),label=resultLabel(row,result.ranking);return <div className={`bo4-ranking-option is-${label.tone}`} key={row.image_id}><div className="bo4-ranking-meta"><span className="bo4-ranking-label">{String(row.rank).padStart(2,'0')} <span>/ {String(result.ranking.length).padStart(2,'0')}</span></span><strong>{label.title}</strong><small>{label.detail}</small></div>{item&&<GarmentCard image={item.preview} name={nameOf(item)} category={labels[row.category]||row.category} tag={row.rank===1?"BEST MATCH":undefined}/>}</div>})}</div></div></dialog></>}
  </section>
}
