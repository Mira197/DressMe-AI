import { useEffect, useState } from 'react'
import { BO2StylistPage } from './BO2StylistPage'
import { SavedLooksPage_bo2 } from './SavedLooksPage_bo2'
import { TryOnModal_bo2, type TryOnItemBO2 } from './TryOnModal_bo2'
import { deleteFavorite_bo2, getFavorites_bo2, saveFavorite_bo2 } from './favorites_api_bo2'
import type { FavoriteOutfitBO2 } from './favorites_types_bo2'
import type { OutfitItemBO2 } from './stylist_types_bo2'
import type { Look } from './data'

export default function BO2Feature({ route, navigate, notify }: {
  route: 'stylist' | 'saved'
  navigate: (route: 'stylist' | 'wardrobe' | 'saved') => void
  notify: (message: string) => void
}) {
  const [favorites, setFavorites] = useState<FavoriteOutfitBO2[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [tryOn, setTryOn] = useState<TryOnItemBO2 | null>(null)
  const [saved, setSaved] = useState<Look[]>(() => {
    try { return JSON.parse(localStorage.getItem('bo2-stylist-looks') || '[]') } catch { return [] }
  })
  const saveLooks = (next: Look[]) => {
    localStorage.setItem('bo2-stylist-looks', JSON.stringify(next))
    setSaved(next)
  }
  const refresh = async () => {
    setLoading(true)
    try { setFavorites((await getFavorites_bo2()).favorites || []); setError(null) }
    catch { setError('Unable to connect to favorites storage.') }
    finally { setLoading(false) }
  }
  useEffect(() => { void refresh() }, [])
  const remove = async (id: string) => {
    await deleteFavorite_bo2(id)
    setFavorites(previous => previous.filter(item => item.id !== id && item.outfit_id !== id))
    notify('Outfit removed from My Saved Looks')
  }
  const toggle = async (outfit: OutfitItemBO2) => {
    if (favorites.some(item => item.outfit_id === outfit.outfit_id || item.id === outfit.outfit_id)) {
      await remove(outfit.outfit_id)
    } else {
      const result = await saveFavorite_bo2(outfit)
      setFavorites(previous => [result, ...previous])
      notify('Outfit saved to My Saved Looks')
    }
  }
  return <div className="bo2-scope">
    {route === 'stylist' && <BO2StylistPage saved={saved} setSaved={saveLooks} savedFavorites={favorites} onToggleFavorite={toggle} tryOn={setTryOn} notify={notify} />}
    {route === 'saved' && <SavedLooksPage_bo2 favorites={favorites} loading={loading} error={error} onRemoveFavorite={remove} onTryOn={setTryOn} onNavigate={navigate} onRefresh={refresh} />}
    {tryOn && <TryOnModal_bo2 item={tryOn} onClose={() => setTryOn(null)} onSave={() => { if (!saved.some(item => item.name === tryOn.name)) saveLooks([...saved, { id: `bo2-try-${Date.now()}`, name: tryOn.name, subtitle: 'Saved from try-on', image: tryOn.image, items: [] }]) }} notify={notify} />}
  </div>
}
