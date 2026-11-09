import { Heart, ArrowUpRight, Check, Minus, Search, Wallet, Layers, Sparkles } from "lucide-react"
import type { Analysis } from "../services/bo4_farah_shopping_api"
import { imageUrl, apiErrorMessage } from "../services/bo4_farah_shopping_api"
import { fashionLabel, shoppingSnapshot } from "../services/bo4_farah_shopping_language"

export default function AnalysisPanel({result,image,saved,onSave,references={},canSave=true}: {
 result:Analysis|null;image:string;saved:boolean;onSave:()=>void;onTryOn:()=>void;
 references?:Record<string,{label:string;image:string}>;canSave?:boolean;
}) {
 const rawVerdict=result?.shopping_verdict||(result?.decision.recommendation==='buy'?'BUY':result?.decision.recommendation==='skip'?'SKIP':'REVIEW')
 const verdict=result&&rawVerdict==='REVIEW'?(result.image_evidence?.exact_match_image_ids?.length||result.redundancy.matches?.length||result.budget.status==='exceeded'?'SKIP':result.budget.status==='affordable'&&(result.purchase_assessment?.idea_count||result.purchase_assessment?.attributes.some(attribute=>attribute.status==='new_in_snapshot'))?'BUY':'SKIP'):rawVerdict
 const copy=result?shoppingSnapshot(result):null
 const matches=result?.redundancy.matches||result?.wardrobe_comparison?.items||[]
 const exact=result?.image_evidence?.exact_match_image_ids||[]
 return <aside className={`evaluation panel ${result?'has-result':'is-waiting'}`} aria-live="polite">
  {result&&copy?<><div className={`bo4-verdict-card verdict-${verdict.toLowerCase()}`}>
   <span className="eyebrow">THE SHOPPING NOTE</span>
   <div className="bo4-verdict-header"><span className="bo4-verdict-symbol">{verdict==='BUY'?<Check/>:verdict==='SKIP'?<Minus/>:<Search/>}</span><h2>{copy.headline}</h2></div>
   <p>{copy.explanation}</p>
   {copy.opportunity&&<p className="bo4-opportunity-note">{copy.opportunity}</p>}
  </div><dl className="bo4-indicators"><div><dt><Wallet size={17}/> Your budget</dt><dd>{copy.budget}</dd></div><div><dt><Layers size={17}/> Your wardrobe</dt><dd>{copy.wardrobe}</dd></div><div><dt><Sparkles size={17}/> The possibilities</dt><dd>{copy.outfits}</dd></div></dl>
  {matches.length>0&&<section className="bo4-redundancy-section" aria-label="Pieces to compare"><span className="eyebrow">ALREADY IN YOUR WARDROBE</span><div className="bo4-redundancy-matches-list">{matches.slice(0,3).map(match=>{const ref=references[match.product_id];return <figure className="bo4-match-card" key={match.product_id}><img src={ref?.image||imageUrl(`/images/${match.product_id}`)} alt={fashionLabel(ref?.label||'Your piece')}/><figcaption>{fashionLabel(ref?.label||'Your piece')}{exact.includes(match.product_id)&&<small>Same photo</small>}</figcaption></figure>})}</div></section>}
  {result.provider_warning&&<p className="bo4-recovery-note" role="status">{apiErrorMessage(result.provider_warning,503)}</p>}
  </>:<div className="bo4-waiting-note"><span className="eyebrow">SHOPPING ADVISOR</span><p>Add a piece to begin.</p><ArrowUpRight aria-hidden="true"/></div>}
  <button type="button" className="btn btn-outline bo4-save-piece" disabled={!image||!canSave} onClick={onSave}><Heart size={17} fill={saved?'currentColor':'none'}/>{saved?'Saved to your wishlist':'Save to wishlist'}</button>
  <small className="bo4-local-storage-note">Saved on this device.</small>
 </aside>
}
