import type {BO1AyaChatWardrobePage} from "../../types/bo1_aya_types"

export default function BO1AyaChatWardrobePageView({page, busy, onPage}: {
  page: BO1AyaChatWardrobePage; busy: boolean; onPage: (page: BO1AyaChatWardrobePage, offset: number) => void
}) {
  if (!Array.isArray(page?.items) || !page.items.every(item => typeof item.name === "string" && Array.isArray(item.fields) && item.fields.every(field => typeof field.label === "string" && typeof field.value === "string"))) return null
  const statusLabel=(value:string)=>({confirmed:"Confirmed",predicted:"Suggested — review needed",unknown:"Unknown",unrecorded:"Source not recorded",unavailable:"Unavailable",unassigned:"Not assigned",not_applicable:"Not applicable",recorded:"Recorded"}[value]??"Source not recorded")
  return <section className="bo1-chat-wardrobe-page" aria-label="Verified wardrobe items">
    <p>{page.items.length ? `Items ${page.offset+1}–${page.offset+page.items.length}` : "No matching items"}{page.total !== null ? ` of ${page.total}` : " — total not available"}.{page.next_offset !== null ? " More items remain." : " End of results."}</p>
    {page.read_at && <small>Snapshot: {new Date(page.read_at).toLocaleString()}. Refresh to check current data.</small>}
    {page.items.map(item=><article className="bo1-chat-item-card" key={item.number}>
      <h4>{item.number}. {item.name}</h4>
      <dl>{item.fields.filter(field=>["Color","Season","Style"].includes(field.label)).map(field=><div key={field.label}><dt>{field.label}</dt><dd>{field.value} <small>{statusLabel(field.status)}</small></dd></div>)}</dl>
      <details><summary>All saved item details</summary><dl>{item.fields.map(field=><div key={field.label}><dt>{field.label}</dt><dd>{field.value} <small>{statusLabel(field.status)}</small></dd></div>)}</dl></details>
    </article>)}
    <button type="button" disabled={busy} onClick={()=>onPage(page,page.offset)}>Refresh these items</button>
    {page.next_offset !== null && <button type="button" disabled={busy} onClick={()=>onPage(page,page.next_offset!)}>Show more wardrobe items</button>}
  </section>
}
