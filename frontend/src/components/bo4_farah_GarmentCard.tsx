import { Check, Plus, X } from "lucide-react"
import type { ReactNode } from "react"
import { fashionLabel } from "../services/bo4_farah_shopping_language"

export default function GarmentCard({image,name,category,index,selected,onSelect,onRemove,children,className="",tag}:{image:string;name:string;category?:string;index?:number;selected?:boolean;onSelect?:()=>void;onRemove?:()=>void;children?:ReactNode;className?:string;tag?:string}) {
 const [title,...details]=fashionLabel(name).split(' · ')
 const photo=<><img src={image} alt={fashionLabel(name)} loading="lazy"/>{index!==undefined&&<span className="bo4-garment-number">{String(index+1).padStart(2,'0')}</span>}{tag&&<span className="bo4-garment-tag">{tag}</span>}{onSelect&&<span className="bo4-garment-select-icon" aria-hidden="true">{selected?<Check size={17}/>:<Plus size={17}/>}</span>}</>
 return <article className={`bo4-garment-card ${selected?'is-selected':''} ${className}`}>
  <div className="bo4-garment-media">{onSelect?<button type="button" aria-label={`${selected?'Remove from look':'Add to look'}: ${fashionLabel(name)}`} aria-pressed={!!selected} onClick={onSelect}>{photo}</button>:<div className="bo4-garment-photo">{photo}</div>}{onRemove&&<button type="button" className="bo4-garment-remove" aria-label={`Remove ${fashionLabel(name)}`} onClick={onRemove}><X size={15}/></button>}</div>
  <div className="bo4-garment-caption"><div>{category&&<small>{category}</small>}<h3>{title}</h3>{details.length>0&&<span className="bo4-garment-tone">{details.join(' · ')}</span>}</div></div>
  {children&&<div className="bo4-garment-controls">{children}</div>}
 </article>
}
