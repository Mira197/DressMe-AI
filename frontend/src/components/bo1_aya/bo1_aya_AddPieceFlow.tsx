import { useRef, useState, type ComponentType } from "react"
import BO1AyaSmartClosetScanner from "./bo1_aya_SmartClosetScanner"
import type { BO1AyaButtonProps } from "./bo1_aya_WardrobeCard"
import { bo1AyaUniqueSavedIds } from "./bo1_aya_wardrobeUXPolicy"
import type { BO1AyaGarment } from "../../types/bo1_aya_types"
import BO1AyaPostAddFashion from "./bo1_aya_PostAddFashion"

export default function BO1AyaAddPieceFlow({ onClose, onAdded, onFashionConfirmed, onViewSaved, imageUrl, Button }: {
  onViewSaved?: (id: string) => Promise<void>;
  onClose: () => void; onAdded: () => Promise<void>; onFashionConfirmed: (id: string) => void;
  imageUrl: (path: string) => string; Button: ComponentType<BO1AyaButtonProps>
}) {
  const [reviewing, setReviewing] = useState(false)
  const [postAddComplete, setPostAddComplete] = useState(false)
  const [queue, setQueue] = useState<BO1AyaGarment[]>([])
  const saved = useRef(new Map<string, BO1AyaGarment>())
  const handled = useRef(new Set<string>())

  const handleSaved = (item: BO1AyaGarment) => {
    saved.current.set(item.metadata.garment_id, item)
  }

  const handleBatchSettled = () => {
    const ids = bo1AyaUniqueSavedIds([...saved.current.keys()]).filter(id => !handled.current.has(id))
    if (ids.length) {
      setQueue(ids.map(id => saved.current.get(id)!))
      setPostAddComplete(false)
      setReviewing(true)
    }
  }

  const handleClose = async () => {
    try {
      await onAdded()
    } finally {
      onClose()
    }
  }

  return (
    <BO1AyaSmartClosetScanner
      Button={Button}
      imageUrl={imageUrl}
      onAdded={async () => {
        // We do not refresh and unmount state during active scanning; refresh happens when closing or finishing
      }}
      onSaved={handleSaved}
      onViewSaved={onViewSaved}
      onBatchSettled={handleBatchSettled}
      extraOptions={
        !reviewing ? (
          <p className="bo1-ux-consent">After you add this item, Aya will suggest a collection. You decide where it belongs.</p>
        ) : undefined
      }
      postAddContent={
        reviewing ? (
          <BO1AyaPostAddFashion
            items={queue}
            onConfirmed={(id) => {
              handled.current.add(id)
              onFashionConfirmed(id)
            }}
            onHandled={(id) => handled.current.add(id)}
            onBack={() => setReviewing(false)}
            onClose={handleClose}
            onComplete={() => setPostAddComplete(true)}
          />
        ) : undefined
      }
      postAddComplete={postAddComplete}
      onClose={handleClose}
    />
  )
}
