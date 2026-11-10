"""Explicit product-type and color constraints for text discovery queries.

FashionCLIP still ranks the candidates. Metadata constraints remove incompatible
types/colors, including legacy records whose type must be inferred from titles.
"""
import re
import unicodedata


def words(value):
    value = unicodedata.normalize('NFKD', value.lower())
    value = ''.join(char for char in value if not unicodedata.combining(char))
    return re.findall(r'[a-z]+', value)


TYPE_TERMS = {
    'slippers': ['slipper', 'slippers', 'flip flop', 'flip flops', 'flipflop', 'flipflops', 'tong', 'tongs', 'pantoufle', 'pantoufles'],
    'sandals': ['sandal', 'sandals', 'sandale', 'sandales'],
    'shoes': ['shoe', 'shoes', 'chaussure', 'chaussures'],
    'sneakers': ['sneaker', 'sneakers', 'trainer', 'trainers', 'sports shoe', 'sports shoes', 'sport shoe', 'sport shoes', 'basket', 'baskets'],
    'boots': ['boot', 'boots', 'botte', 'bottes', 'bottine', 'bottines'],
    'heels': ['heel', 'heels', 'pump', 'pumps', 'escarpin', 'escarpins', 'talon', 'talons'],
    'flats': ['flat', 'flats', 'ballerine', 'ballerines'],
    'loafers': ['loafer', 'loafers', 'mocassin', 'mocassins'],
    'tshirts': ['t shirt', 't shirts', 'tshirt', 'tshirts', 'tee', 'tees'],
    'shirts': ['shirt', 'shirts', 'chemise', 'chemises'],
    'tops': ['top', 'tops', 'topwear', 'haut', 'hauts'],
    'blouses': ['blouse', 'blouses', 'chemisier', 'chemisiers'],
    'sweaters': ['sweater', 'sweaters', 'jumper', 'jumpers', 'pullover', 'pullovers', 'pull', 'pulls'],
    'sweatshirts': ['sweatshirt', 'sweatshirts', 'sweat', 'sweats'],
    'hoodies': ['hoodie', 'hoodies', 'hooded sweatshirt', 'hooded sweatshirts'],
    'cardigans': ['cardigan', 'cardigans', 'gilet', 'gilets'],
    'kurtas': ['kurta', 'kurtas', 'kurti', 'kurtis'],
    'shrugs': ['shrug', 'shrugs', 'bolero', 'boleros'],
    'tank_tops': ['tank top', 'tank tops', 'debardeur', 'debardeurs'],
    'jeans': ['jean', 'jeans', 'denim'],
    'trousers': ['trouser', 'trousers', 'pant', 'pants', 'pantalon', 'pantalons'],
    'shorts': ['short', 'shorts', 'bermuda', 'bermudas'],
    'bottoms': ['bottom', 'bottoms', 'bottomwear', 'bas'],
    'leggings': ['legging', 'leggings'],
    'jeggings': ['jegging', 'jeggings'],
    'track_pants': ['track pant', 'track pants', 'jogger', 'joggers', 'jogging', 'joggings'],
    'capris': ['capri', 'capris', 'pantacourt', 'pantacourts'],
    'dresses': ['dress', 'dresses', 'robe', 'robes'],
    'skirts': ['skirt', 'skirts', 'jupe', 'jupes'],
    'jackets': ['jacket', 'jackets', 'veste', 'vestes', 'blouson', 'blousons'],
    'blazers': ['blazer', 'blazers'],
    'coats': ['coat', 'coats', 'manteau', 'manteaux'],
    'raincoats': ['raincoat', 'raincoats', 'rain jacket', 'rain jackets', 'impermeable', 'impermeables'],
    'waistcoats': ['waistcoat', 'waistcoats', 'vest', 'vests'],
    'outerwear': ['outerwear'],
    'bags': ['bag', 'bags', 'sac', 'sacs'],
    'handbags': ['handbag', 'handbags', 'sac a main', 'sacs a main'],
    'backpacks': ['backpack', 'backpacks', 'rucksack', 'rucksacks', 'sac a dos', 'sacs a dos'],
    'clutches': ['clutch', 'clutches', 'pochette', 'pochettes'],
    'wallets': ['wallet', 'wallets', 'portefeuille', 'portefeuilles'],
    'belts': ['belt', 'belts', 'ceinture', 'ceintures'],
    'watches': ['watch', 'watches', 'wristwatch', 'wristwatches', 'montre', 'montres'],
    'sunglasses': ['sunglasses', 'sunglass', 'lunettes de soleil'],
    'glasses': ['glasses', 'spectacles', 'lunettes'],
    'scarves': ['scarf', 'scarves', 'foulard', 'foulards', 'echarpe', 'echarpes'],
    'caps': ['cap', 'caps', 'casquette', 'casquettes'],
    'hats': ['hat', 'hats', 'chapeau', 'chapeaux'],
    'socks': ['sock', 'socks', 'chaussette', 'chaussettes'],
    'gloves': ['glove', 'gloves', 'gant', 'gants'],
    'jewelry': ['jewelry', 'jewellery', 'bijou', 'bijoux'],
    'earrings': ['earring', 'earrings', 'boucle d oreille', 'boucles d oreilles'],
    'necklaces': ['necklace', 'necklaces', 'collier', 'colliers'],
    'pendants': ['pendant', 'pendants', 'pendentif', 'pendentifs'],
    'bracelets': ['bracelet', 'bracelets'],
    'rings': ['ring', 'rings', 'bague', 'bagues'],
    'accessories': ['accessory', 'accessories', 'accessoire', 'accessoires'],
}
COLOR_TERMS = {
    'multicolor': ['multi', 'multicolor', 'multicolour', 'multicolored', 'multicoloured', 'multicolore', 'multicolores'],
    'black': ['black', 'noir', 'noire', 'noirs', 'noires'],
    'white': ['white', 'blanc', 'blanche', 'blancs', 'blanches'],
    'blue': ['blue', 'bleu', 'bleue', 'bleus', 'bleues'],
    'red': ['red', 'rouge', 'rouges'],
    'green': ['green', 'vert', 'verte', 'verts', 'vertes'],
    'yellow': ['yellow', 'jaune', 'jaunes'],
    'pink': ['pink', 'rose', 'roses'],
    'grey': ['grey', 'gray', 'gris', 'grise'],
    'brown': ['brown', 'marron', 'brun', 'brune'],
    'beige': ['beige'], 'purple': ['purple', 'violet', 'violette'],
    'orange': ['orange'], 'navy': ['navy', 'marine'], 'cream': ['cream', 'creme'],
    'silver': ['silver', 'argent', 'argente', 'argentee'],
    'gold': ['gold', 'golden', 'or', 'dore', 'doree'],
    'bronze': ['bronze'], 'copper': ['copper', 'cuivre', 'cuivree'],
    'charcoal': ['charcoal', 'anthracite'], 'khaki': ['khaki', 'kaki'],
    'lavender': ['lavender', 'lavande'], 'magenta': ['magenta'],
    'teal': ['teal'], 'tan': ['tan'], 'steel': ['steel', 'acier'],
    'maroon': ['maroon', 'burgundy', 'bordeaux'], 'turquoise': ['turquoise'],
    'peach': ['peach', 'peche'], 'rust': ['rust', 'rouille'], 'olive': ['olive'],
}
GENDER_TERMS = {
    'Men': ['men', 'man', 'mens', 'male', 'homme', 'hommes'],
    'Women': ['women', 'woman', 'womens', 'female', 'femme', 'femmes'],
    'Unisex': ['unisex', 'unisexe', 'mixte', 'mixtes'],
    'Boys': ['boy', 'boys', 'garcon', 'garcons'],
    'Girls': ['girl', 'girls', 'fille', 'filles'],
}
TYPE_CATEGORIES = {
    'shoes': 'Shoes', 'slippers': 'Shoes', 'sandals': 'Shoes',
    'tshirts': 'Tops', 'shirts': 'Tops', 'jeans': 'Bottoms', 'trousers': 'Bottoms',
    'shorts': 'Bottoms',
    'dresses': 'Dresses', 'skirts': 'Bottoms', 'jackets': 'Outerwear', 'bags': 'Accessories',
}
for category, kinds in {
    'Shoes': ['sneakers', 'boots', 'heels', 'flats', 'loafers'],
    'Tops': ['tops', 'blouses', 'sweaters', 'sweatshirts', 'hoodies', 'cardigans', 'kurtas', 'shrugs', 'tank_tops'],
    'Bottoms': ['bottoms', 'leggings', 'jeggings', 'track_pants', 'capris'],
    'Outerwear': ['blazers', 'coats', 'raincoats', 'waistcoats', 'outerwear'],
    'Accessories': ['handbags', 'backpacks', 'clutches', 'wallets', 'belts', 'watches', 'sunglasses',
                    'glasses', 'scarves', 'caps', 'hats', 'socks', 'gloves', 'jewelry', 'earrings',
                    'necklaces', 'pendants', 'bracelets', 'rings', 'accessories'],
}.items():
    TYPE_CATEGORIES.update({kind: category for kind in kinds})

TYPE_CHILDREN = {
    'shoes': {'sneakers', 'boots', 'heels', 'flats', 'loafers'},
    'bags': {'handbags', 'backpacks', 'clutches'},
    'jewelry': {'earrings', 'necklaces', 'pendants', 'bracelets', 'rings'},
}
BROAD_CATEGORIES = {'tops', 'bottoms', 'outerwear', 'accessories'}


def contains(tokens, phrase):
    needle = words(phrase)
    return any(tokens[i:i + len(needle)] == needle for i in range(len(tokens) - len(needle) + 1))


def types_in(value):
    tokens = words(value)
    found = {kind for kind, aliases in TYPE_TERMS.items() if any(contains(tokens, alias) for alias in aliases)}
    # A dataset title can include 'Flip Flops Shoes'; prefer its specific type.
    if 'slippers' in found or 'sandals' in found:
        found.discard('shoes')
    if 'tshirts' in found:
        found.discard('shirts')
    if 'jeans' in found:
        found.discard('trousers')
    for parent, children in TYPE_CHILDREN.items():
        if found.intersection(children):
            found.discard(parent)
    for parent, children in {
        'tops': {'tank_tops'}, 'trousers': {'track_pants'}, 'skirts': {'leggings'},
        'sweatshirts': {'hoodies'}, 'jackets': {'raincoats'}, 'glasses': {'sunglasses'},
    }.items():
        if found.intersection(children):
            found.discard(parent)
    return found


def one_edit_apart(left, right):
    """One insertion, deletion, substitution or adjacent transposition."""
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) == len(right):
        differences = [i for i, (a, b) in enumerate(zip(left, right)) if a != b]
        if len(differences) <= 1:
            return True
        return (len(differences) == 2 and differences[1] == differences[0] + 1
                and left[differences[0]] == right[differences[1]]
                and left[differences[1]] == right[differences[0]])
    shorter, longer = sorted([left, right], key=len)
    return any(longer[:i] + longer[i + 1:] == shorter for i in range(len(longer)))


def corrected_query_tokens(query):
    vocabulary = {}
    for group, mapping in [('type', TYPE_TERMS), ('color', COLOR_TERMS), ('gender', GENDER_TERMS)]:
        for kind, aliases in mapping.items():
            for alias in aliases:
                tokens = words(alias)
                if len(tokens) == 1:
                    vocabulary.setdefault(tokens[0], set()).add((group, kind))
    # Preserve legitimate compound-type/style words before fuzzy correction.
    # For example 'tank top' must never become the color 'tan', nor 'mini'
    # become 'mint'. Unknown misspellings still use the unambiguous edit rule.
    from ai.vision.outfit_styles import STYLE_GROUPS
    protected = {token for mapping in [TYPE_TERMS,COLOR_TERMS,GENDER_TERMS]
                 for aliases in mapping.values() for alias in aliases for token in words(alias)}
    protected.update(token for _,styles in STYLE_GROUPS for style in styles for token in words(style))
    protected.update(['wideleg','crossbody','analogue','athletic','training'])
    corrected = []
    for token in words(query):
        if token in protected or token in vocabulary or len(token) < 4:
            corrected.append(token)
            continue
        candidates = [term for term in vocabulary if one_edit_apart(token, term)]
        meanings = set().union(*(vocabulary[term] for term in candidates)) if candidates else set()
        # Never guess when equally close words refer to different types or colors.
        corrected.append(sorted(candidates)[0] if len(meanings) == 1 else token)
    return corrected


def constraints_for(query):
    tokens = corrected_query_tokens(query)
    types = types_in(' '.join(tokens))
    colors = {color for color, aliases in COLOR_TERMS.items() if any(contains(tokens, alias) for alias in aliases)}
    return types, colors


def genders_for(query):
    tokens = corrected_query_tokens(query)
    return {gender for gender, aliases in GENDER_TERMS.items()
            if any(contains(tokens, alias) for alias in aliases)}


def matches_gender(product, genders):
    if not genders:
        return True
    # Catalogue labels only; never infer a person's gender from the photograph.
    label = product.get('gender')
    if label:
        actual = {gender for gender in GENDER_TERMS
                  if label.lower() == gender.lower()}
    else:
        tokens = words(product['title'])
        actual = {gender for gender, aliases in GENDER_TERMS.items()
                  if any(contains(tokens, alias) for alias in aliases)}
    return bool(actual.intersection(genders))


def matches_constraints(product, constraints):
    types, colors = constraints
    if types:
        # New imports preserve the dataset article type; old catalogue entries use titles.
        actual = types_in(product.get('article_type') or product['title'])
        compatible = {kind for kind in types
                      if product.get('category') == TYPE_CATEGORIES[kind]
                      and (kind in BROAD_CATEGORIES or kind in actual
                           or bool(actual.intersection(TYPE_CHILDREN.get(kind, set()))))}
        if not compatible:
            return False
    if colors:
        color_tokens = words(product.get('color') or product['title'])
        for color in colors:
            if not any(contains(color_tokens, alias) for alias in COLOR_TERMS[color]):
                return False
    return True
