import type { Analysis } from "./bo4_farah_shopping_api"

export const categoryNames:Record<string,string>={tops:"Tops",bottoms:"Trousers & skirts",dresses:"Dresses",outerwear:"Jackets & coats",footwear:"Shoes",bags:"Bags",accessories:"Accessories"}
const words:Record<string,string>={"blazer structuré":"Tailored blazer","pantalon habillé":"Tailored trousers","short de sport":"Athletic shorts","veste de sport":"Sports jacket","chaussures de sport":"Trainers","chaussures à talons":"Heels","sac à main":"Handbag","robe habillée":"Dress","veste en jean":"Denim jacket","veste en cuir":"Leather jacket",mocassins:"Loafers",escarpins:"Heels",bottines:"Ankle boots",baskets:"Trainers",sandales:"Sandals",bottes:"Boots",chemise:"Shirt",manteau:"Coat",pantalon:"Trousers",jupe:"Skirt",robe:"Dress",veste:"Jacket",pull:"Knitwear",cardigan:"Cardigan",blouse:"Blouse",sac:"Bag",bijou:"Jewellery",bijoux:"Jewellery",ceinture:"Belt",foulard:"Scarf",chapeau:"Hat",haut:"Top",chaussures:"Shoes",accessoire:"Accessory",noir:"Black",blanc:"White",beige:"Beige",bleu:"Blue",marron:"Brown",gris:"Grey",rouge:"Red",rose:"Pink",vert:"Green",jaune:"Yellow",orange:"Orange",violet:"Purple",multicolore:"Multicolour",uni:"Solid","rayé":"Striped",carreaux:"Checked","imprimé":"Printed","ajustée":"Fitted",droite:"Straight",ample:"Relaxed",courte:"Short",moyenne:"Mid-length",longue:"Long",quotidien:"Everyday",travail:"Work","occasion habillée":"Dressy","streetwear expérimental":"Experimental streetwear","week-end":"Weekend",autre:"Other"}
Object.assign(words,{"pantalon décontracté":"Casual trousers","short décontracté":"Casual shorts","veste décontractée":"Casual jacket","veste d’apparence cuir":"Leather-look jacket","chemise habillée":"Dress shirt","chemise décontractée":"Casual shirt","maillot de sport":"Sports jersey","sweat à capuche":"Hoodie","débardeur":"Tank top","chaussures habillées":"Dress shoes","chaussures de course":"Running shoes","baskets de ville":"Casual trainers","robe décontractée":"Casual dress","robe de sport":"Sports dress","sac à dos":"Backpack","sac de sport":"Sports bag","lunettes de soleil":"Sunglasses","Article à identifier":"Unidentified piece",écharpe:"Scarf",combinaison:"Jumpsuit",legging:"Leggings",jogging:"Joggers",jean:"Jeans",short:"Shorts",tongs:"Flip-flops"})
export function fashionLabel(value:string|null|undefined):string {
 if(!value)return "Your piece"
 // One pass: translating "courte" to "Short" must not translate the output
 // again as the French garment name "short" ("Shorts").
 const keys=Object.keys(words).sort((a,b)=>b.length-a.length).map(key=>key.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'))
 const text=value.replace(new RegExp(`(?<![\\p{L}])(?:${keys.join('|')})(?![\\p{L}])`,"giu"),match=>words[match.toLowerCase()]||match)
 return text.charAt(0).toUpperCase()+text.slice(1)
}
words.ivoire='Ivory'
export function outfitEmptyMessage(result:Analysis):string {
 const status=result.purchase_assessment?.occasion_status
 if(status==='no_admissible_or_complete_outfit'&&result.purchase_assessment?.intended_occasion)
  return 'No outfit could be proposed for this occasion with the available pieces. Try another occasion or review your selection.'
 return 'No outfit ideas yet. Add a top and trousers, or a dress, plus shoes to build a look.'
}

export function shoppingSnapshot(result:Analysis) {
 const paired=result.purchase_assessment?.piece_comparisons?.find(p=>p.owned_image_id===result.redundancy.matches?.[0]?.product_id)||result.purchase_assessment?.piece_comparisons?.[0]
 const sameType=paired?.criteria.some(c=>c.criterion==='garment_type'&&c.status==='same')
 const differentColour=paired?.criteria.some(c=>c.criterion==='color'&&c.status==='different')
 const colourVariant=!!sameType&&!!differentColour&&!paired?.exact_image_match
 const exact=Math.max(result.image_evidence?.exact_match_image_ids?.length||0,result.wardrobe_comparison?.exact_image_match_ids?.length||0,result.purchase_assessment?.exact_image_ids?.length||0)
 const matches=result.redundancy.matches?.length||0
 const ideas=result.purchase_assessment?.idea_count||0
 const novelty=result.purchase_assessment?.attributes.filter(a=>a.status==='new_in_snapshot'&&a.candidate_value)||[]
 const currency=result.budget.price_currency||'TND'
 const budget=result.budget.status==='affordable'?`${result.budget.amount_difference} ${currency} left after this purchase.`:result.budget.status==='exceeded'?`${result.budget.overrun} ${currency} over your budget.`:result.budget.status==='incompatible_currency'?'Price and budget use different currencies. No conversion has been applied.':'Add a price and budget to see the impact.'
 const wardrobe=exact?'The exact same photo is saved with a piece in your wardrobe.':matches?`${matches} piece${matches===1?'':'s'} to compare. A visual resemblance does not establish a duplicate.`:result.redundancy.status==='no_comparable_items'?'No other piece of this type in the wardrobe you added.':['empty_wardrobe','wardrobe_unavailable'].includes(result.redundancy.status)?'Add your pieces to compare this purchase.':'Wardrobe comparison is unavailable.'
 const ranked=result.purchase_assessment?.outfit_ideas.find(i=>i.ranking_evaluated&&i.ranking_comparison==='same_context_candidates'&&(i.candidate_count||0)>1)
 const outfits=ranked?ranked.candidate_rank===1?'This piece ranked first among the options tried with this look.':'A piece you already own ranked above this item when paired with the same outfit.':ideas?`${ideas} outfit ${ideas===1?'idea':'ideas'} to explore with your pieces.`:outfitEmptyMessage(result)
 const colour=paired?.criteria.find(c=>c.criterion==='color')
 const explanation=result.budget.status==='exceeded'?`This piece is ${result.budget.overrun} ${currency} beyond your budget. Reconsider the price before committing.`:exact?'This exact photo is already saved in your wardrobe. If it is the same piece you own, skip this purchase unless you intend to replace it.':colourVariant?`These appear to be the same type of piece in ${fashionLabel(colour?.candidate_value)} and ${fashionLabel(colour?.owned_value)}. This adds a colour option, rather than a confirmed new use${result.budget.status==='affordable'?`; ${result.budget.amount_difference} ${currency} would remain after purchase`:''}.`:novelty.length?`${novelty.map(a=>fashionLabel(a.candidate_value)).join(' · ')}: a difference from your comparable pieces. ${result.budget.status==='affordable'?'The price fits your budget.':'Add the price and your budget to complete the picture.'}`:matches?`Your wardrobe search returned comparison candidates; resemblance is not confirmed. ${result.budget.status==='affordable'?'The price fits your budget; its added value is less clear.':'Check the details and price before deciding.'}`:result.budget.status==='affordable'&&result.redundancy.status==='no_comparable_items'?`This adds a garment type not currently represented in your uploaded wardrobe. ${ideas?`${ideas} outfit ${ideas===1?'idea is':'ideas are'} available to explore; `:''}${result.budget.amount_difference} ${currency} would remain after purchase. Choose it if it fills a need; outfit suitability is not confirmed.`:result.budget.status==='affordable'?'The price fits your budget. More wardrobe evidence would help establish what this purchase adds.':'Add a price, your budget and wardrobe pieces to make this advice more useful.'
 const modelVerdict=result.shopping_verdict||(result.decision.recommendation==='buy'?'BUY':result.decision.recommendation==='skip'?'SKIP':'REVIEW')
 const verdict=modelVerdict==='REVIEW'?(exact||matches||result.budget.status==='exceeded'?'SKIP':result.budget.status==='affordable'&&(novelty.length>0||ideas>0)?'BUY':'SKIP'):modelVerdict
 const expansionOpportunity=verdict==='REVIEW'&&result.budget.status==='affordable'&&result.redundancy.status==='no_comparable_items'&&!exact&&!matches&&ideas>0&&result.purchase_assessment?.occasion_status!=='no_admissible_or_complete_outfit'
 const headline=result.budget.status==='exceeded'?'Let this one go.':exact?'Avoid buying it twice.':verdict==='BUY'?"That’s a yes.":'Let this one go.'
 const opportunity=expansionOpportunity?'A new type of piece is a welcome possibility, not a drawback. The purchase decision is still open.':null
 return {budget,wardrobe,outfits,explanation,headline,opportunity,exactImageMatch:exact>0}
}
