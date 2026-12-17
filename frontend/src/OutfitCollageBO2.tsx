/**
 * DressMe BO2 — Phase 2B: Premium Editorial Flat-Lay Visualization (Alta-Inspired)
 *
 * Renders a seamless, continuous fashion flat-lay composition on a pure white studio canvas,
 * displaying the exact recommended garments without individual product card frames,
 * borders, category badges, or intrusive labels.
 */

import React, { useState } from 'react'
import { Sparkles, Shirt, Footprints, ShoppingBag, Layers, Scissors } from 'lucide-react'
import type { GarmentItemBO2, OutfitItemBO2 } from './stylist_types_bo2'
import './OutfitCollage_bo2.css'

export interface OutfitCollageBO2Props {
  outfit: OutfitItemBO2 | null
  occasion: string
  onTryOn?: (item: {
    name: string
    image: string
    details?: string
    garments?: GarmentItemBO2[]
  }) => void
  className?: string
}

type SlotType = 'outerwear' | 'top' | 'bottom' | 'shoes' | 'accessory' | 'other'

interface ClassifiedGarment {
  garment: GarmentItemBO2
  slot: SlotType
  slotClass: string
  originalIndex: number
}

/**
 * Classify a garment into its anatomical flat-lay slot based on category, article_type, and name.
 */
function classifySlot(category: string = '', articleType: string = '', name: string = ''): SlotType {
  const c = category.toLowerCase()
  const a = articleType.toLowerCase()
  const n = name.toLowerCase()

  if (
    c.includes('outer') ||
    a.includes('jacket') ||
    a.includes('blazer') ||
    a.includes('coat') ||
    a.includes('sweater') ||
    a.includes('cardigan') ||
    a.includes('shrug') ||
    n.includes('jacket') ||
    n.includes('blazer') ||
    n.includes('coat') ||
    n.includes('sweater')
  ) {
    return 'outerwear'
  }

  if (
    c.includes('top') ||
    a.includes('shirt') ||
    a.includes('t-shirt') ||
    a.includes('tshirt') ||
    a.includes('blouse') ||
    a.includes('top') ||
    a.includes('polo') ||
    n.includes('shirt') ||
    n.includes('t-shirt') ||
    n.includes('tshirt') ||
    n.includes('blouse')
  ) {
    return 'top'
  }

  if (
    c.includes('bottom') ||
    a.includes('jean') ||
    a.includes('trouser') ||
    a.includes('skirt') ||
    a.includes('pant') ||
    a.includes('short') ||
    a.includes('jegging') ||
    a.includes('track pant') ||
    n.includes('jean') ||
    n.includes('trouser') ||
    n.includes('jegging') ||
    n.includes('skirt')
  ) {
    return 'bottom'
  }

  if (
    c.includes('footwear') ||
    c.includes('shoe') ||
    a.includes('shoe') ||
    a.includes('sneaker') ||
    a.includes('heel') ||
    a.includes('flat') ||
    a.includes('sandal') ||
    a.includes('boot') ||
    a.includes('wedge') ||
    n.includes('shoe') ||
    n.includes('sneaker') ||
    n.includes('heel') ||
    n.includes('flat') ||
    n.includes('sandal') ||
    n.includes('wedge')
  ) {
    return 'shoes'
  }

  if (
    c.includes('access') ||
    a.includes('bag') ||
    a.includes('handbag') ||
    a.includes('backpack') ||
    a.includes('clutch') ||
    a.includes('watch') ||
    a.includes('belt') ||
    a.includes('scarf') ||
    a.includes('jewel') ||
    a.includes('goggle') ||
    n.includes('bag') ||
    n.includes('watch')
  ) {
    return 'accessory'
  }

  return 'other'
}

/**
 * Return an appropriate Lucide icon component for missing-image fallbacks.
 */
function getSlotIcon(slot: SlotType) {
  switch (slot) {
    case 'outerwear':
      return Layers
    case 'top':
      return Shirt
    case 'bottom':
      return Scissors
    case 'shoes':
      return Footprints
    case 'accessory':
      return ShoppingBag
    default:
      return Sparkles
  }
}

export function OutfitCollageBO2({
  outfit,
  occasion,
  onTryOn,
  className = '',
}: OutfitCollageBO2Props) {
  const [failedImages, setFailedImages] = useState<Record<string, boolean>>({})

  if (!outfit || !outfit.garments || outfit.garments.length === 0) {
    return (
      <div className={`flatlay-canvas ${className}`}>
        <div className="flatlay-fallback">
          <div className="flatlay-fallback-icon">
            <Sparkles size={18} />
          </div>
          <span className="flatlay-fallback-text">No Garments Available</span>
        </div>
      </div>
    )
  }

  // Classify each garment into an anatomical slot
  const classified: ClassifiedGarment[] = outfit.garments.map((g, idx) => {
    const slot = classifySlot(g.category, g.article_type, g.name)
    const slotClass = `slot-${slot}`
    return {
      garment: g,
      slot,
      slotClass,
      originalIndex: idx,
    }
  })

  const count = classified.length
  const hasOuterwear = classified.some((c) => c.slot === 'outerwear')
  const hasAccessory = classified.some((c) => c.slot === 'accessory')

  // Determine dynamic grid layout class based on garment composition
  let layoutClass = 'layout-generic'
  if (count === 3) {
    layoutClass = 'layout-3'
  } else if (count === 4) {
    layoutClass = hasOuterwear ? 'layout-4-outerwear' : 'layout-4-accessory'
  } else if (count === 5) {
    layoutClass = 'layout-5'
  }

  const handleImageError = (identifier: string) => {
    setFailedImages((prev) => ({ ...prev, [identifier]: true }))
  }

  return (
    <div
      className={`flatlay-canvas ${className}`}
      aria-label={`${occasion} outfit flat-lay composition — Look ${outfit.rank}`}
    >
      {/* Discreet floating watermark */}
      <div className="flatlay-watermark">
        Editorial Flat-Lay · Look #{outfit.rank}
      </div>

      {/* Seamless Flat-Lay Canvas (No cards, no borders, no labels) */}
      <div className={`flatlay-board ${layoutClass}`} role="region" aria-label="Garment flat-lay">
        {classified.map((item, idx) => {
          const { garment, slot, slotClass } = item
          const imgKey = garment.image_url || `${garment.name}-${idx}`
          const isFailed = !garment.image_url || failedImages[imgKey]
          const SlotIcon = getSlotIcon(slot)

          return (
            <div
              key={`${garment.name}-${idx}`}
              className={`flatlay-slot ${slotClass}`}
              onClick={() => {
                if (onTryOn && garment.image_url) {
                  onTryOn({
                    name: garment.name,
                    image: garment.image_url,
                    details: `${garment.category} · ${garment.color || 'Neutral'}`,
                    garments: [garment],
                  })
                }
              }}
              title={`${garment.name} (${garment.category})`}
            >
              {!isFailed ? (
                <img
                  src={garment.image_url}
                  alt={garment.name}
                  className="flatlay-img"
                  loading="lazy"
                  onError={() => handleImageError(imgKey)}
                />
              ) : (
                <div className="flatlay-fallback">
                  <div className="flatlay-fallback-icon">
                    <SlotIcon size={18} />
                  </div>
                  <span className="flatlay-fallback-text">{garment.name}</span>
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

// Export default and alias for backwards compatibility
export default OutfitCollageBO2
