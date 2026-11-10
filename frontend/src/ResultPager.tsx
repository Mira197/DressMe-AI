export default function ResultPager({ shown, total, onMore, onAll }: { shown: number; total: number; onMore: () => void; onAll: () => void }) {
  if (!total) return null
  const visible = Math.min(shown, total)
  return <div className="bo5-result-pager" role="group" aria-label="Product display controls">
    <span aria-live="polite">{visible} / {total} produits affichés</span>
    {visible < total && <>
      <button type="button" className="btn btn-outline" onClick={onMore}>Afficher {Math.min(8, total - visible)} produits de plus</button>
      <button type="button" className="btn btn-soft" onClick={onAll}>Afficher tous les produits</button>
    </>}
  </div>
}
