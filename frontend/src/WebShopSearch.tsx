import { useEffect, useState } from 'react'
import { ExternalLink } from 'lucide-react'
import { localizedShoppingQuery, shoppingLinks, type ShoppingMarket } from './webShopping'

export default function WebShopSearch({ query, market, compact = false, label = 'ce produit' }: { query: string; market: ShoppingMarket; compact?: boolean; label?: string }) {
  const suggested = localizedShoppingQuery(query, market)
  const [edited, setEdited] = useState(suggested)
  useEffect(() => setEdited(suggested), [suggested])
  const links = shoppingLinks(edited, market)
  const body = <>
    <label className="form-label">Recherche envoyée aux boutiques
      <input aria-label={`Recherche web pour ${label}`} value={edited} maxLength={500} onChange={event => setEdited(event.target.value)} placeholder="Ex. brown leather belt men" />
    </label>
    <div className="bo5-shop-links">{links.map(link => <a className="btn btn-outline" key={link.name} href={link.url} target="_blank" rel="noopener noreferrer">{link.name}<ExternalLink size={15} aria-hidden="true" /></a>)}</div>
    {!links.length && <p>Décris le vêtement ou l’accessoire pour rechercher en ligne.</p>}
    <small>Ouvre les résultats du site dans un nouvel onglet. Vérifie les couleurs, tailles, prix, stocks et la livraison chez le vendeur. Seuls les mots affichés sont transmis lorsque tu ouvres un lien.</small>
  </>
  return compact ? <details className="bo5-web-shopping"><summary>Rechercher en vente sur le web</summary>{body}</details>
    : <section className="panel bo5-web-shopping" aria-label="Recherche sur les sites de vente"><h2>Trouver en vente sur le web</h2><p>Recherche des vêtements et accessoires au-delà du catalogue DressMe.</p>{body}</section>
}
