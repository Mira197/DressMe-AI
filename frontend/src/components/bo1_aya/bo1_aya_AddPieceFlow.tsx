import { useRef, useState, type ComponentType } from "react"
import BO1AyaSmartClosetScanner from "./bo1_aya_SmartClosetScanner"
import type { BO1AyaButtonProps } from "./bo1_aya_WardrobeCard"
import { bo1AyaUniqueSavedIds } from "./bo1_aya_wardrobeUXPolicy"
export default function BO1AyaAddPieceFlow({ onClose, onAdded, onArrange, imageUrl, Button }: {
  onClose: () => void; onAdded: () => Promise<void>; onArrange: (ids: string[]) => void;
  imageUrl: (path: string) => string; Button: ComponentType<BO1AyaButtonProps>
}) {
  const [suggest, setSuggest] = useState(false)
  const saved = useRef<string[]>([])
  return <BO1AyaSmartClosetScanner Button={Button} imageUrl={imageUrl} onAdded={onAdded}
    onSaved={item => { saved.current = bo1AyaUniqueSavedIds([...saved.current, item.metadata.garment_id]) }}
    extraOptions={<label className="bo1-ux-consent"><input type="checkbox" checked={suggest} onChange={e => setSuggest(e.target.checked)} />Me proposer une collection après l’ajout. Je vérifierai chaque rangement avant de le confirmer.</label>}
    onClose={() => { onClose(); if (suggest && saved.current.length) onArrange(saved.current) }} />
}
