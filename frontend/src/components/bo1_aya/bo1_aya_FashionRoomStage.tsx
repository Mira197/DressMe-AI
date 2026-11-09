import type { CSSProperties } from "react"
import type { BO1AyaGarment } from "../../types/bo1_aya_types"
import { BO1_AYA_ROOM_ZONES, type BO1AyaRoom, type BO1AyaRoomId } from "./bo1_aya_fashionRoomsPolicy"
import { BO1AyaFashionImage, bo1AyaFashionLabel } from "./bo1_aya_FashionCornerGallery"

function Ornaments({ id }: { id: BO1AyaRoomId }) {
  if (id === "wardrobe") return <><div className="ceiling-light" /><div className="wall-inlay" /></>
  if (id === "beauty") return <><div className="vanity-mirror"><span /></div><div className="vanity-table" /><div className="vanity-stool" /><div className="vanity-light left" /><div className="vanity-light right" /></>
  if (id === "sneaker") return <><div className="wall-word">EVERY<br />DAY, A<br />NEW STEP.</div><div className="display-plinth" /></>
  return <><div className="boutique-arch" /><div className="boutique-lamp" /></>
}
function Furniture({ id, index }: { id: BO1AyaRoomId; index: number }) {
  if (id === "wardrobe" && index < 3) return <span className="furniture rail"><i /><b /><em /></span>
  if (id === "wardrobe") return <span className="furniture folded-shelves"><i /><i /></span>
  if (id === "beauty" && index === 1) return <span className="furniture drawer"><i /></span>
  if (id === "beauty") return <span className="furniture beauty-shelf"><i /><i /><b /></span>
  if (id === "sneaker") return <span className="furniture niches">{Array.from({length:6}, (_,i) => <i key={i} />)}</span>
  return <span className="furniture showcase"><i /><b /></span>
}
export default function BO1AyaFashionRoomStage({ room, interactive = false, groups, selectedCorner, selectedId, onCorner, onArticle }: {
  room: BO1AyaRoom; interactive?: boolean; groups: ReadonlyMap<string, BO1AyaGarment[]>
  selectedCorner?: string; selectedId?: string | null; onCorner?: (corner: string) => void; onArticle?: (id: string) => void
}) {
  return <div className={`room-stage stage-${room.id} ${interactive ? "interactive" : "cover-stage"}`}
    role={interactive ? "group" : undefined} aria-label={interactive ? `Showroom interactif : ${room.name}` : undefined} aria-hidden={interactive ? undefined : true}>
    <div className="room-floor" /><div aria-hidden="true"><Ornaments id={room.id} /></div>
    {room.corners.map((corner,index) => {
      const [left,top,width,height] = BO1_AYA_ROOM_ZONES[room.id][index]
      const style: CSSProperties = {left:`${left}%`,top:`${top}%`,width:`${width}%`,height:`${height}%`}
      const photo = groups.get(corner[0])?.[0]
      const className = `zone zone-${index}${selectedCorner === corner[0] ? " selected" : ""}`
      const decor = <span aria-hidden="true"><Furniture id={room.id} index={index} /></span>
      if (!interactive) return <div key={corner[0]} className={`${className} decor-zone`} style={style}>{decor}</div>
      return <button key={corner[0]} type="button" className={className} style={style} data-room-corner={corner[0]}
        aria-label={`Explorer ${corner[1]} — ${corner[2]}`} aria-pressed={selectedCorner === corner[0]} onClick={() => onCorner?.(corner[0])}>
        {decor}{photo && room.id !== "sneaker" && <span className="zone-photo" data-confirmed-article={photo.metadata.garment_id} aria-hidden="true"><BO1AyaFashionImage key={photo.image_url} item={photo} /></span>}
        <span className="zone-label"><span>{corner[1]}</span><b aria-hidden="true">↗</b></span>
      </button>
    })}
    {interactive && room.id === "sneaker" && room.corners.flatMap((corner,group) => (groups.get(corner[0]) || []).slice(0,group ? 2 : 6).map((item,index) =>
      <button key={item.metadata.garment_id} type="button" data-room-article={item.metadata.garment_id} data-confirmed-article={item.metadata.garment_id}
        className={`stage-product${selectedId === item.metadata.garment_id ? " is-selected" : ""}`}
        style={{left:`${group ? 72 : 13 + index % 3 * 16.6}%`,top:`${25 + (group ? index : Math.floor(index / 3)) * 31}%`,width:`${group ? 16 : 13}%`,height:"22%"}}
        aria-label={`Ouvrir ${bo1AyaFashionLabel(item)} — confirmed collection ${corner[1]}`} onClick={() => onArticle?.(item.metadata.garment_id)}>
        <BO1AyaFashionImage key={item.image_url} item={item} /><span>Explore ↗</span>
      </button>))}
    <span className="scene-caption">Illustrated setting · photos from your confirmed collections</span>
  </div>
}
