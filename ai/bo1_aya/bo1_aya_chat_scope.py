"""Deterministic web-chat scope gate. No model, tool, network or storage access."""
import re
import unicodedata

REFUSAL = "I'm Aya, your personal fashion stylist. I can help with your wardrobe, outfits, colors and style, but not with that topic."
def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', text.casefold()) if not unicodedata.combining(c))

FASHION = re.compile(r'\b(wardrobe|closet|clothes|clothing|garment|outfit|wear|wearing|fashion|stylist|style|dressme|bo1|aya|3d|studio|shirt|jeans|trousers|pants|sunglasses|jacket|coat|dress|skirt|shoes|sneakers|boots|handbag|accessor\w*|jewel\w*|fabric|textile|laundry|sleeve|scarf|blazer|sweater|socks|belt|color|colour|dressing|vetement|tenue|couleur|veste|chemise|pantalon)\b')
DENIED = re.compile(r'(?:\b(?:write|generate|debug|run|execute|fix)\b.{0,40}\b(?:python|javascript|code|program|sql|script)\b|\bcapital of\b|\b(?:solve|calculate|what is)\s+\d+\s*[+*/×x−-]\s*\d+|\b(?:politic\w*|election|president|prime minister|homework|calculus|algebra)\b|\b(?:medical|legal|financial) advice\b|\b(?:diagnos\w*|prescri\w*|invest\w*|stock price|tax return|lawsuit)\b)')
SMALL_TALK = re.compile(r'^(?:hi|hello|hey|bonjour(?: sans cible)?|salut|thanks?|thank you|good (?:morning|afternoon|evening)|how are you|who are you|what can you do)[!.?\s]*$')
FOLLOWUP = re.compile(r'^(?:tell me more|more details|parle de|what about|how about|and |which one|why\b|yes\b|no\b|continue\b|the (?:first|second|third|next|last)|show (?:more|the next)|what (?:color|colour) (?:is|are) (?:it|that|they|those)\b|is (?:it|that)|are (?:they|those)|can (?:it|they)|remind me)')

def fashion_scope_allowed(message: str, *, has_context: bool = False) -> bool:
    text = normalized(message).strip()
    if re.search(r'\d+\s*[+*/×]\s*\d+',text) and not re.search(r'\b(cm|inches|waist|chest|length|fabric|pattern|measurement|dimensions)\b',text):
        return False
    # Explicit unrelated tasks cannot become permitted by appending a fashion word.
    if DENIED.search(text):
        # A genuinely mixed request may retain its separately phrased fashion part.
        parts = re.split(r'(?<=[.!?;])\s+|\s+and\s+(?=(?:what|write|solve|explain|calculate)\b)', text)
        return len(parts) > 1 and any(FASHION.search(p) and not DENIED.search(p) for p in parts)
    # Merely addressing Aya or mentioning a generic "style"/"color" is not a
    # fashion intent (e.g. "Aya, what color is Mars?").
    subject = re.sub(r'\b(?:aya|style|color|colour|3d|studio)\b', '', text)
    fashion_intent = FASHION.search(subject) or re.search(r'\b(?:my|personal|fashion) style\b|\b(?:color|colour) (?:palette|matching|combinations?|theory)\b',text)
    greeting = SMALL_TALK.fullmatch(text) or re.fullmatch(r'(?:hi|hello|hey|thanks|thank you)[,!\s]+(?:aya|there|my friend)[!.?\s]*',text)
    return bool(fashion_intent or greeting or (has_context and FOLLOWUP.search(text)))
