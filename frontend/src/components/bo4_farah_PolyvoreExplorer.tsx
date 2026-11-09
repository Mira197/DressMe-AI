import { useEffect, useState } from "react"
import { analyzeCase, getCases, imageUrl, type PolyvoreCase, type Fitb } from "../services/bo4_farah_shopping_api"

export default function PolyvoreExplorer() {
  const [cases, setCases] = useState<PolyvoreCase[]>([])
  const [selected, setSelected] = useState(0)
  const [result, setResult] = useState<Fitb | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const [choice, setChoice] = useState<string | null>(null)
  useEffect(() => { let active = true; getCases().then(data => { if (active) setCases(data) }).catch(e => { if (active) setError(e.message) }).finally(() => { if (active) setLoading(false) }); return () => { active = false } }, [])
  const current = cases.find(c => c.case === selected)
  const evaluate = async () => { setLoading(true); setError(""); setResult(null); try { setResult(await analyzeCase(selected)) } catch (e) { setError((e as Error).message) } finally { setLoading(false) } }
  return <section className="panel compatible bo4-explorer">
    <div className="section-head"><div><span className="eyebrow">Explorer des tenues · Polyvore</span><h2>Tenue de référence</h2></div><select aria-label="Cas Polyvore" disabled={loading} value={selected} onChange={e => { setSelected(Number(e.target.value)); setResult(null); setChoice(null); setError("") }}>{cases.map(c => <option key={c.case} value={c.case}>Cas {c.case + 1}</option>)}</select></div>
    <p>Ces exemples ne sont ni vos vêtements ni des offres marchandes. Les photos restent sur cet ordinateur. Le classement explore les ressemblances ; il ne valide pas l’accord d’une tenue.</p>
    {error && <p role="alert">{error}</p>}{loading && <p role="status">Chargement…</p>}
    {!loading && !cases.length && !error && <p>Aucun exemple disponible sur cet ordinateur.</p>}
    {current && <><div className="bo4-reference-grid">{current.visible_items.map(item => <article key={item.item_id}><img src={imageUrl(item.image_url)} alt={`Référence ${item.category || "catégorie inconnue"}`} /><span>{item.category || "Catégorie inconnue"}</span></article>)}<article className="bo4-masked">Position {current.blank_position}<br />Article masqué</article></div>
      <h3>Quatre propositions</h3><div className="bo4-reference-grid">{current.candidates.map(item => <button type="button" className="bo4-candidate" aria-pressed={choice === item.option} disabled={loading} onClick={() => setChoice(item.option)} key={item.option}><img src={imageUrl(item.image_url)} onError={() => setError("Une photo de cet exemple est indisponible. Essayez un autre exemple.")} alt={`Candidat ${item.option}`} /><strong>{item.option}</strong><small>{item.category || "Catégorie inconnue"}</small></button>)}</div>
      <button type="button" className="btn btn-primary" disabled={loading} onClick={evaluate}>Comparer les propositions</button></>}
    {result && <div aria-live="polite"><h3>Ordre de ressemblance avec la tenue</h3><p>Ce classement ne désigne pas la tenue la mieux assortie.</p>{result.ranking.ranking.map(row => <p key={row.letter}>{row.rank}. Proposition {row.letter}{choice === row.letter ? " · votre sélection" : ""}</p>)}<details><summary>Réponse d’origine — après comparaison</summary><p>{result.ranking.source_answer}, rang {result.ranking.source_answer_rank}</p></details><p>Les autres propositions ne sont pas des incompatibilités prouvées.</p></div>}
  </section>
}
