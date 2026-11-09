import { useEffect, useId, useRef, type ReactNode } from "react"
import { X } from "lucide-react"

let scrollLocks=0
let originalOverflow=""

/** Persistent content, native focus containment, and balanced nested scroll locks. */
export default function Overlay({open,onClose,title,variant="modal",children,className=""}:{
 open:boolean;onClose:()=>void;title:string;variant?:"modal"|"drawer";children:ReactNode;className?:string
}) {
 const dialog=useRef<HTMLDialogElement>(null)
 const titleId=useId()
 const close=useRef(onClose);close.current=onClose
 useEffect(()=>{
  if(!open)return
  const node=dialog.current
  if(!node)return
  const trigger=document.activeElement as HTMLElement|null
  if(scrollLocks++===0){originalOverflow=document.documentElement.style.overflow;document.documentElement.style.overflow="hidden"}
  if(!node.open){
   try{node.showModal()}catch(error){if(!node.open)throw error}
  }
  node.querySelector<HTMLElement>('.bo4-overlay-close')?.focus({preventScroll:true})
  return ()=>{
   if(node.open)node.close()
   if(--scrollLocks===0)document.documentElement.style.overflow=originalOverflow
   if(trigger?.isConnected)trigger.focus({preventScroll:true})
  }
 },[open])
 return <dialog ref={dialog} className={`bo4-overlay bo4-overlay-${variant} ${className}`} aria-labelledby={titleId}
  onKeyDown={event=>{
   if(event.key!=='Tab')return
   const items=Array.from(event.currentTarget.querySelectorAll<HTMLElement>('button:not(:disabled),a[href],input:not(:disabled),select:not(:disabled),textarea:not(:disabled),[tabindex="0"]'))
    .filter(item=>item.getClientRects().length>0&&getComputedStyle(item).visibility!=='hidden'&&getComputedStyle(item).opacity!=='0')
   const first=items[0],last=items[items.length-1]
   if(!first){event.preventDefault();return}
   if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus()}
   else if(!event.shiftKey&&(document.activeElement===last||!event.currentTarget.contains(document.activeElement))){event.preventDefault();first.focus()}
  }}
  onCancel={event=>{event.preventDefault();close.current()}}
  onClick={event=>{if(event.target!==event.currentTarget)return;const box=event.currentTarget.getBoundingClientRect();if(event.clientX<box.left||event.clientX>box.right||event.clientY<box.top||event.clientY>box.bottom)close.current()}}>
  <header className="bo4-overlay-heading"><div><span className="eyebrow">DRESSME / YOUR SHOPPING EDIT</span><h2 id={titleId}>{title}</h2></div><button type="button" className="bo4-overlay-close" aria-label={`Close ${title.toLowerCase()}`} onClick={()=>close.current()}><X size={20}/></button></header>
  <div className="bo4-overlay-content">{children}</div>
 </dialog>
}
