import type { Recognition, Upload, ConfirmedAttributes } from './bo4_farah_shopping_api'

type Draft = {
  attributes:ConfirmedAttributes;
  currency:string;
  file: File | null; preview: string; upload: Upload | null;
  recognition: Recognition | null; category: string;
  categorySource: 'unknown' | 'suggested' | 'user_confirmed';
  title: string; price: string; url: string; linkStatus: 'empty' | 'typed' | 'invalid' | 'import_failed' | 'imported';
  confirmed: boolean; identifying: boolean; recognitionUnavailable: boolean;
}
export type ProductState = Draft & { revision: number; imageEpoch: number; previous: Draft | null }
export const emptyProduct: ProductState = {
  attributes:{}, currency:'TND', file:null, preview:'', upload:null, recognition:null, category:'', categorySource:'unknown',
  title:'', price:'', url:'', linkStatus:'empty', confirmed:false, identifying:false,
  recognitionUnavailable:false, revision:0, imageEpoch:0, previous:null,
}
export function articleName(recognition:Recognition|null, category='', attributes:ConfirmedAttributes={}):string {
  const labels:Record<string,string>={tops:'Haut',bottoms:'Pantalon ou jupe',dresses:'Robe',outerwear:'Veste',footwear:'Chaussures',bags:'Sac',accessories:'Accessoire'}
  const label=recognition?.fine_item_label||recognition?.item_label||labels[category]||'Article à identifier'
  const color=attributes.color||recognition?.detected_attributes?.values.color
  return color?`${label} · ${color}`:label
}
export function canAnalyzeProduct(state:ProductState):boolean {
  // A merchant URL still needs explicit photo/link association. A local image
  // with an available category needs no redundant confirmation click.
  return !!state.file && !!state.upload && !!state.category && !state.identifying && state.linkStatus!=='invalid'
    && (!state.url.trim() || state.confirmed)
}
export function linkState(value: string): Draft['linkStatus'] {
  if (!value.trim()) return 'empty'
  try {
    const url = new URL(value)
    if (!['http:', 'https:'].includes(url.protocol) || !url.hostname || url.username || url.password || /\s/.test(value)) return 'invalid'
    return 'typed'
  } catch { return 'invalid' }
}
export type ProductAction =
  | { type:'attributes'; value:ConfirmedAttributes }
  | { type:'url'; value:string }
  | { type:'image'; file:File; preview:string }
  | { type:'imported'; file:File; preview:string; upload:Upload; title:string; price:string; currency?:string; category?:string|null }
  | { type:'uploaded'; epoch:number; upload:Upload }
  | { type:'identified'; epoch:number; value:Recognition }
  | { type:'identification_failed'; epoch:number }
  | { type:'category' | 'price' | 'title' | 'currency'; value:string }
  | { type:'confirm' | 'remove' | 'keep_previous' | 'cancel_link' | 'unsupported_link' }

export function productReducer(state: ProductState, action: ProductAction): ProductState {
  const next = { ...state, revision:state.revision+1 }
  switch (action.type) {
    case 'attributes': return {...next,attributes:action.value,confirmed:false}
    case 'url': {
      if (state.url === action.value) return state
      const { previous:discardPrevious, revision:discardRevision, imageEpoch:discardEpoch, ...snapshot } = state
      const previous = state.file ? { ...snapshot, identifying:false } : state.previous
      return { ...emptyProduct, revision:next.revision, imageEpoch:state.imageEpoch+1,
        url:action.value, linkStatus:linkState(action.value), previous }
    }
    case 'image':
      return { ...emptyProduct, revision:next.revision, imageEpoch:state.imageEpoch+1,
        file:action.file, preview:action.preview, url:state.url, linkStatus:linkState(state.url),
        identifying:true }
    case 'imported':
      return {...emptyProduct,revision:next.revision,imageEpoch:state.imageEpoch+1,
        file:action.file,preview:action.preview,upload:action.upload,title:action.title,price:action.price,currency:action.currency||'TND',
        category:action.category||'',categorySource:action.category?'suggested':'unknown',
        url:state.url,linkStatus:'imported',identifying:true,confirmed:true}
    case 'uploaded':
      return action.epoch === state.imageEpoch ? { ...state, upload:action.upload } : state
    case 'identified':
      if (action.epoch !== state.imageEpoch || !state.file) return state
      return { ...next, identifying:false, recognition:action.value,
        title:state.title||articleName(action.value,action.value.category||'',action.value.detected_attributes?.values||{}),
        category:state.categorySource === 'user_confirmed' ? state.category : action.value.category || '',
        categorySource:state.categorySource === 'user_confirmed' ? 'user_confirmed' : action.value.category ? 'suggested' : 'unknown' }
    case 'identification_failed':
      return action.epoch === state.imageEpoch ? { ...next, identifying:false, recognitionUnavailable:true } : state
    case 'currency': return {...next,currency:action.value}
    case 'price': return { ...next, price:action.value, confirmed:state.linkStatus==='imported' }
    case 'title': return { ...next, title:action.value, confirmed:false }
    case 'category': return { ...next, category:action.value, categorySource:'user_confirmed', confirmed:false }
    case 'confirm':
      if (!state.file || state.identifying || state.linkStatus === 'invalid') return state
      return { ...next, confirmed:true }
    case 'unsupported_link':
      return state.url && state.linkStatus !== 'invalid' ? { ...next, linkStatus:'import_failed', confirmed:false } : state
    case 'keep_previous':
      if (!state.previous || state.linkStatus === 'invalid') return state
      return { ...state.previous, revision:next.revision, imageEpoch:state.imageEpoch+1,
        url:state.url, linkStatus:state.linkStatus, confirmed:false, identifying:false, previous:null }
    case 'cancel_link':
      return { ...(state.previous || (state.file ? state : emptyProduct)), revision:next.revision, imageEpoch:state.imageEpoch+1,
        url:'', linkStatus:'empty', confirmed:false, identifying:false, previous:null }
    case 'remove':
      return { ...emptyProduct, revision:next.revision, imageEpoch:state.imageEpoch+1,
        url:state.url, linkStatus:state.linkStatus }
  }
}
