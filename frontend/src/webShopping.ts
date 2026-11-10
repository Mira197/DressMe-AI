export type ShoppingMarket = 'international' | 'tn' | 'fr'

const frenchTerms: Record<string, string> = {
  't-shirt': 't-shirt', 'tank top': 'débardeur', 'track pants': 'pantalon de jogging', 'capri pants': 'pantacourt', 'flat shoes': 'ballerines',
  'jacket': 'veste', 'blazer': 'blazer', 'coat': 'manteau', 'shirt': 'chemise', 'sweater': 'pull', 'jeans': 'jeans', 'trousers': 'pantalon',
  'shorts': 'short', 'skirt': 'jupe', 'dress': 'robe', 'shoes': 'chaussures', 'sneakers': 'baskets', 'boots': 'bottes', 'sandals': 'sandales',
  'slippers': 'pantoufles', 'bag': 'sac', 'hat': 'chapeau', 'watch': 'montre', 'hoodie': 'sweat à capuche', 'sweatshirt': 'sweat', 'cardigan': 'gilet',
  'blouse': 'blouse', 'kurta': 'kurta', 'leggings': 'legging', 'heels': 'chaussures à talons', 'loafers': 'mocassins', 'backpack': 'sac à dos',
  'handbag': 'sac à main', 'wallet': 'portefeuille', 'belt': 'ceinture', 'cap': 'casquette', 'sunglasses': 'lunettes de soleil', 'scarf': 'écharpe',
  'gloves': 'gants', 'socks': 'chaussettes', 'necklace': 'collier', 'earrings': 'boucles d’oreilles', 'bracelet': 'bracelet', 'ring': 'bague', 'pendant': 'pendentif',
  'men': 'homme', 'women': 'femme', 'unisex': 'unisexe', 'boys': 'garçon', 'girls': 'fille',
  'black': 'noir', 'white': 'blanc', 'blue': 'bleu', 'navy': 'bleu marine', 'grey': 'gris', 'brown': 'marron', 'red': 'rouge', 'green': 'vert',
  'yellow': 'jaune', 'pink': 'rose', 'purple': 'violet', 'cream': 'crème', 'silver': 'argenté', 'gold': 'doré', 'charcoal': 'gris anthracite',
  'khaki': 'kaki', 'maroon': 'bordeaux', 'teal': 'bleu canard', 'leather': 'cuir', 'crossbody': 'bandoulière', 'straight': 'droit',
}
const frenchPattern = new RegExp(`\\b(${Object.keys(frenchTerms).sort((a, b) => b.length - a.length).join('|')})\\b`, 'gi')
export function localizedShoppingQuery(query: string, market: ShoppingMarket) {
  return market === 'international' ? query : query.replace(frenchPattern, word => frenchTerms[word.toLowerCase()])
}

export function textShoppingQuery(query: string, requiredColor: string, knownColors: string[]) {
  if (!requiredColor) return query.trim()
  const colors = new Set([...knownColors, 'noir', 'noire', 'blanc', 'blanche', 'bleu', 'bleue', 'gris', 'grise', 'marron', 'rouge', 'vert', 'verte', 'jaune', 'rose', 'violet', 'violette', 'argent', 'argenté', 'doré', 'crème'])
  const words = query.trim().split(/\s+/).filter(word => !colors.has(word.toLowerCase()))
  return [...words, requiredColor].join(' ').trim()
}

export function shoppingLinks(query: string, market: ShoppingMarket) {
  const clean = query.trim().replace(/\s+/g, ' ').slice(0, 500)
  if (!clean) return []
  const google = (extra: string, shopping = false) => {
    const params = new URLSearchParams({ q: [clean, extra].filter(Boolean).join(' '), hl: market === 'international' ? 'en' : 'fr' })
    if (market !== 'international') params.set('gl', market)
    if (shopping) params.set('tbm', 'shop')
    return `https://www.google.com/search?${params}`
  }
  if (market === 'tn') return [
    { name: 'Boutiques en Tunisie', url: google('acheter Tunisie vêtements accessoires') },
    { name: 'Dabchy via Google', url: google('site:dabchy.com') },
    { name: 'ZEN via Google', url: google('site:zen.com.tn') },
    { name: 'HA via Google', url: google('site:ha.com.tn') },
  ]
  return [
    { name: 'Google Shopping', url: google('', true) },
    { name: market === 'fr' ? 'Amazon France' : 'Amazon', url: `https://www.amazon.${market === 'fr' ? 'fr' : 'com'}/s?${new URLSearchParams({ k: clean })}` },
    { name: 'eBay', url: `https://www.ebay.${market === 'fr' ? 'fr' : 'com'}/sch/i.html?${new URLSearchParams({ _nkw: clean })}` },
  ]
}

export function pieceShoppingQuery(piece: { type: string; color?: string; secondaryColor?: string; style?: string; target?: string }) {
  return [...new Set([piece.target, piece.color, piece.secondaryColor, piece.style, piece.type]
    .map(value => value?.trim()).filter((value): value is string => Boolean(value)))].join(' ')
}
