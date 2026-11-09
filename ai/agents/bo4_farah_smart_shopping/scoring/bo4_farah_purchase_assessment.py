"""Evidence-only purchase enrichment with bounded hybrid outfit generation.

Attribute differences use explicit confirmations or labelled local zero-shot
estimates, never filenames or image-image similarity alone. Structural outfit
templates and occasion admissibility remain separate from learned ranking.
"""
from itertools import product
from decimal import Decimal

LABELS = {'tops':'haut','bottoms':'pantalon ou jupe','dresses':'robe',
          'outerwear':'veste ou manteau','footwear':'chaussures','bags':'sac','accessories':'accessoire'}
ATTRIBUTES = {'color':'couleur','pattern':'motif','texture':'texture apparente','silhouette':'coupe','length':'longueur'}
GARMENT_LABELS = {
    'tailored trousers':'pantalon habillé','casual trousers':'pantalon décontracté',
    'jeans':'jean','athletic shorts':'short de sport','casual shorts':'short décontracté',
    'skirt':'jupe','leggings':'legging','joggers':'jogging',
    'tailored blazer':'blazer structuré','casual jacket':'veste décontractée',
    'sports jacket':'veste de sport','coat':'manteau','denim jacket':'veste en jean',
    'leather jacket':'veste d’apparence cuir','dress shirt':'chemise habillée',
    'casual shirt':'chemise décontractée','t-shirt':'t-shirt','sports jersey':'maillot de sport',
    'blouse':'blouse','sweater':'pull','hoodie':'sweat à capuche','tank top':'débardeur',
    'loafers':'mocassins','dress shoes':'chaussures habillées','ankle boots':'bottines',
    'boots':'bottes','high heels':'chaussures à talons','sandals':'sandales',
    'running shoes':'chaussures de course','casual sneakers':'baskets de ville',
    'formal dress':'robe habillée','casual dress':'robe décontractée','sports dress':'robe de sport',
    'jumpsuit':'combinaison','handbag':'sac à main','backpack':'sac à dos','sports bag':'sac de sport',
    'scarf':'écharpe','hat':'chapeau','belt':'ceinture','sunglasses':'lunettes de soleil','jewelry':'bijou'}


def outfit_observations(profiles):
    """Descriptions of evidence, never a hardcoded stylistic approval."""
    uses={'business clothing':'bureau','formal occasion clothing':'habillé',
          'casual everyday clothing':'décontracté','athletic exercise clothing':'sport',
          'outdoor activity clothing':'plein air','experimental streetwear clothing':'streetwear expérimental'}
    observed=sorted({uses[p['usage']] for p in profiles if p and p.get('usage') in uses})
    descriptions=[]
    if observed:
        descriptions.append('Usages visuels estimés : '+', '.join(observed)+'.')
    if len(observed)>1:
        descriptions.append('Cette composition mélange plusieurs usages estimés ; leur association n’est pas une compatibilité démontrée.')
    if any(not p or not p.get('usage') for p in profiles):
        descriptions.append('Certaines pièces ne disposent pas de caractéristiques visuelles exploitables.')
    return descriptions


def assess(candidate, wardrobe, hashes, *, selected=None, detected_attributes=None, garment_types=None,
           garment_profiles=None):
    """Accept validated UploadedItems; hashes map opaque IDs to verified SHA256."""
    wardrobe = wardrobe or []
    detected_attributes = detected_attributes or {}
    def attribute(item, name):
        declared=getattr(item.confirmed_attributes,name)
        return declared if declared is not None else detected_attributes.get(item.image_id,{}).get(name)
    garment_types = garment_types or {}
    garment_profiles = garment_profiles or {}
    candidate_type = garment_types.get(candidate.image_id)
    comparable = [i for i in wardrobe if candidate.category and i.category == candidate.category
                  and (not candidate_type or not garment_types.get(i.image_id)
                       or candidate_type == garment_types[i.image_id])]
    exact = [i.image_id for i in wardrobe if hashes[i.image_id] == hashes[candidate.image_id]]
    comparisons = []
    for item in comparable:
        criteria = []
        for axis in ('garment_type', 'usage', 'color', 'pattern', 'silhouette', 'length'):
            if axis in ('garment_type', 'usage'):
                left = garment_profiles.get(candidate.image_id, {}).get(axis)
                right = garment_profiles.get(item.image_id, {}).get(axis)
                if axis == 'garment_type':
                    left = left or candidate_type
                    right = right or garment_types.get(item.image_id)
                source = 'automatic_visual_estimate'
            else:
                left, right = attribute(candidate, axis), attribute(item, axis)
                source = ('user_confirmed' if getattr(candidate.confirmed_attributes, axis) is not None
                          and getattr(item.confirmed_attributes, axis) is not None else 'automatic_visual_estimate')
            criteria.append({'criterion':axis,'candidate_value':left,'owned_value':right,
                             'status':'unknown' if left is None or right is None else 'same' if left == right else 'different',
                             'source':source if left is not None and right is not None else 'unknown'})
        comparisons.append({'owned_image_id':item.image_id,'criteria':criteria,
                            'exact_image_match':item.image_id in exact,'product_identity_verified':False})
    evidence = []
    for name, label in ATTRIBUTES.items():
        value = attribute(candidate, name)
        known = [(i.image_id, attribute(i,name)) for i in comparable if attribute(i,name) is not None]
        automatic = (value is not None and getattr(candidate.confirmed_attributes,name) is None
                     or any(getattr(i.confirmed_attributes,name) is None and attribute(i,name) is not None for i in comparable))
        if value is not None and any(identifier in exact and other != value for identifier, other in known):
            state = 'conflicting_confirmations'
            text = f'{label.capitalize()} : vos indications diffèrent pour une même photo. Corrigez-les avant de conclure.'
        elif value is None or not known:
            state = 'unknown'
            text = f'{label.capitalize()} : renseignez les attributs des deux pièces pour les comparer.'
        elif any(v == value for _, v in known):
            state = 'represented'
            text = f'{label.capitalize()} déjà renseignée pour une pièce comparable.'
        elif len(known) == len(comparable):
            state = 'new_in_snapshot'
            text = f'{label.capitalize()} différente de toutes les pièces comparables renseignées.'
        else:
            state = 'partially_different'
            text = f'{label.capitalize()} différente des pièces renseignées ; d’autres restent à préciser.'
        if automatic and value is not None:
            differences=sorted({other for _,other in known if other != value})
            if state == 'new_in_snapshot':
                text=f'{label.capitalize()} détectée : {value}, contre {", ".join(differences)} dans vos pièces comparables.'
            elif state == 'represented':
                text=f'{label.capitalize()} détectée : {value}, déjà présente dans votre sélection.'
            elif not known:
                text=f'{label.capitalize()} détectée : {value}.'
        evidence.append({'attribute':name,'candidate_value':value,'comparisons':known,
                         'status':state,'source':'automatic_visual_estimate' if automatic else 'user_confirmed' if value is not None else 'unknown',
                         'observation':text})
    # Category is a comparison filter, not proof of image or product identity.
    category_status = ('unknown' if not candidate.category or not wardrobe else
                       'represented' if comparable else 'new_in_snapshot')
    ideas = propose_outfits(candidate, wardrobe, hashes)
    selected = selected or []
    selected_categories = [i.category for i in selected]
    composition_categories = [candidate.category] + selected_categories
    missing_categories = [c for c in ('footwear',) if c not in composition_categories]
    if 'dresses' not in composition_categories:
        missing_categories += [c for c in ('tops', 'bottoms') if c not in composition_categories]
    selected_ids = [i.image_id for i in selected]
    self_in_context = any(hashes[i] == hashes[candidate.image_id] for i in selected_ids)
    return {'method_version':'evidence_coverage_v2','category_status':category_status,
            'comparable_count':len(comparable),'exact_image_ids':exact,'attributes':evidence,
            'piece_comparisons':comparisons,
            'outfit_ideas':ideas,'idea_count':len(ideas),'idea_limit':6,
            'selected_outfit':{'image_ids':[candidate.image_id]+selected_ids,
                              'categories':[candidate.category]+selected_categories,
                              'self_image_present':self_in_context,
                              'missing_categories':missing_categories,
                              'repeated_categories':sorted({c for c in composition_categories if c and composition_categories.count(c)>1}),
                              'compatibility_validated':False},
            'outfit_guidance':('Votre garde-robe ne permet pas encore de composer une tenue complète avec cet article. Ajoutez les catégories manquantes, sans avoir à sélectionner une tenue.'
                              if not ideas else 'Ces compositions sont proposées à partir de votre garde-robe, sans sélection préalable.'),
            'limitations':['Attributs automatiques estimés par vocabulaire fermé ; corrections utilisateur prioritaires.',
                           'Idées non classées ; nombre borné, sans score de polyvalence.',
                           'La nouveauté ne prouve pas l’utilité d’un achat.'],
            'detected_attributes':detected_attributes.get(candidate.image_id,{})}



OCCASION_CONSTRAINTS = {
    'sport': {
        'blocked_garment_types': {'formal dress', 'high heels', 'dress shoes', 'loafers'},
        'blocked_usages': {'formal occasion clothing', 'business clothing'},
        'reason': 'Cette pièce est clairement orientée vers une tenue habillée ou professionnelle.',
    },
    'work': {
        'blocked_garment_types': {'sports dress'},
        'blocked_usages': {'athletic exercise clothing'},
        'reason': 'Cette pièce est clairement destinée à une activité physique.',
    },
}


def _item_profile(item, profiles):
    if profiles is None:
        return None
    profile = profiles.get(item.image_id)
    if profile is None:
        return None
    if hasattr(profile, 'model_dump'):
        return profile.model_dump()
    return profile


def occasion_admissibility(idea, profiles=None, occasion=None):
    """Apply only explicit, evidence-backed blocking constraints.

    Missing visual evidence remains unknown. This function never infers a
    dress code from a broad category or from an image filename.
    """
    if not occasion or occasion not in OCCASION_CONSTRAINTS:
        return {'status': 'not_requested' if not occasion else 'no_blocking_rule',
                'blocking_reasons': [], 'unknown_reasons': [], 'soft_preferences': []}
    rules = OCCASION_CONSTRAINTS[occasion]
    blocking = []
    unknown = []
    for item in idea.get('members', []):
        profile = _item_profile(item, profiles)
        if not profile:
            unknown.append(f'caractéristiques inconnues pour {item.image_id}')
            continue
        garment_type = profile.get('garment_type')
        usage = profile.get('usage')
        if garment_type in rules['blocked_garment_types'] or usage in rules['blocked_usages']:
            blocking.append(rules['reason'])
    if blocking:
        return {'status': 'blocked', 'blocking_reasons': sorted(set(blocking)),
                'unknown_reasons': sorted(set(unknown)), 'soft_preferences': []}
    return {'status': 'admissible', 'blocking_reasons': [],
            'unknown_reasons': sorted(set(unknown)), 'soft_preferences': []}


def _spread(values, limit):
    if len(values) <= limit:
        return values
    if limit <= 1:
        return values[:1]
    indexes = {round(i * (len(values) - 1) / (limit - 1)) for i in range(limit)}
    return [values[index] for index in sorted(indexes)]


def _composition_title(categories):
    labels = [LABELS.get(category, 'pièce') for category in categories[1:] if category]
    return 'Association ' + ' + '.join(labels) if labels else 'Association à essayer'


def propose_outfits(candidate, wardrobe, hashes, *, pool_limit=6, profiles=None,
                    intended_occasion=None):
    """All authorized wardrobe items, independent of any manual outfit subset.

    Caller resolves and hashes actual local images first. Candidate/reference
    photo equality is excluded even when stored with different identifiers.
    """
    groups = {}
    seen = {hashes[candidate.image_id]}
    for item in sorted(wardrobe, key=lambda i:(hashes[i.image_id],i.image_id)):
        digest = hashes[item.image_id]
        if digest in seen or not item.category:
            continue
        seen.add(digest)
        groups.setdefault(item.category, []).append(item)
    # Structural coverage only: dress OR top+bottom, plus footwear. Layers,
    # bags and accessories are optional additions when they are actually
    # present; they are never invented to complete a look.
    templates = [('dresses','footwear'),('tops','bottoms','footwear')]
    ideas = []
    raw = []
    raw_signatures = set()
    for template in templates if candidate.category else []:
        if candidate.category in ('dresses','tops','bottoms','footwear') and candidate.category not in template:
            continue
        slots = tuple(c for c in template if c != candidate.category)
        if any(not groups.get(c) for c in slots):
            continue
        base_combinations=list(product(*(groups[c] for c in slots)))
        base_combinations=_spread(base_combinations, max(pool_limit * 8, 64))
        optional_categories=[category for category in ('outerwear','bags','accessories')
                             if category != candidate.category and groups.get(category)]
        optional_choices=[()]
        for category in optional_categories:
            optional_choices.extend((item,) for item in groups[category])
        if len(optional_categories)>1:
            optional_choices.extend(product(*(groups[category] for category in optional_categories)))
        optional_choices=_spread(optional_choices, max(pool_limit * 2, 24))
        for combination in base_combinations:
            for additions in optional_choices:
                members=list(combination)+list(additions)
                ids=[candidate.image_id]+[i.image_id for i in members]
                categories=[candidate.category]+[i.category for i in members]
                signature=frozenset(ids)
                if len(signature) != len(ids) or signature in raw_signatures:
                    continue
                idea={'image_ids':ids,'categories':categories,'members':[candidate]+members,
                            'composition_status':'structural_candidate_only',
                            'title':_composition_title(categories),
                            'explanation':'Une composition à essayer avec les vêtements que vous avez fournis.',
                            'compatibility_validated':False}
                admissibility=occasion_admissibility(idea, profiles, intended_occasion)
                if admissibility['status']=='blocked':
                    continue
                idea['occasion_admissibility']=admissibility
                idea.pop('members')
                raw.append(idea)
                raw_signatures.add(signature)
    # Keep the exploration broad while bounding the quadratic diversity pass.
    bounded_raw=_spread(raw, max(pool_limit * 12, 96))
    ideas=select_diverse_ideas(bounded_raw, pool_limit)
    return ideas


def select_diverse_ideas(ideas, limit=3):
    """Bounded garment coverage, not a fashion compatibility ranking."""
    pool=list(ideas);chosen=[];seen=set();seen_signatures=set()
    main_categories={'tops','bottoms','dresses','footwear'}
    seen_main=set()
    while pool and len(chosen)<limit:
        def key(n):
            idea=pool[n]
            members=set(idea['image_ids'][1:])
            categories=idea.get('categories',[None]*len(idea['image_ids']))
            main_members={identifier for identifier,category in zip(
                idea['image_ids'][1:],categories[1:])
                if category in main_categories}
            signature=tuple(sorted(categories,key=lambda value:value or ''))
            main_signature=tuple(sorted([
                (identifier,category) for identifier,category in zip(
                    idea['image_ids'][1:],categories[1:])
                if category in main_categories], key=lambda value:value[0]))
            new=len(members-seen)
            new_main=len(main_members-seen_main)
            new_categories=len(set(categories[1:])-{
                category for selected in chosen for category in selected.get('categories',[])[1:]})
            repeated_signature=signature in seen_signatures
            repeated_main=main_signature in {
                tuple(sorted([
                (identifier,category) for identifier,category in zip(
                    selected['image_ids'][1:],selected.get('categories',[None]*len(selected['image_ids']))[1:])
                if category in main_categories], key=lambda value:value[0]))
                for selected in chosen
            }
            return (not repeated_main, new_main, not repeated_signature,
                    new_categories, new, -len(main_members & seen_main),
                    -len(members & seen), -n)
        index=max(range(len(pool)),key=key)
        idea=pool.pop(index);chosen.append(idea);seen.update(idea['image_ids'][1:])
        categories=idea.get('categories',[None]*len(idea['image_ids']))
        seen_main.update({identifier for identifier,category in zip(
            idea['image_ids'][1:],categories[1:]) if category in main_categories})
        seen_signatures.add(tuple(sorted(categories,key=lambda value:value or '')))
    return chosen


def select_evidence_ideas(ideas, limit=3):
    """Pareto layers, then garment coverage: no learned or arbitrary weights.

    A context mean cannot compensate for a weaker least-relevant constituent.
    Neither dimension is fashion compatibility. Optional evaluated compatibility
    is a separate objective, so it cannot silently erase the requested occasion.
    Incomparable candidates remain incomparable; diversity breaks presentation
    ties, not a claim that the selected outfit is objectively better.
    """
    def objectives(idea):
        evidence=idea.get('occasion_evidence')
        values=[]
        if evidence:
            values=[evidence.get('weakest_item_score',evidence['score']),evidence['score']]
        if idea.get('ranking_evaluated') or idea.get('compatibility_validated'):
            values.append(idea['score'])
        return values
    pool=list(ideas);chosen=[];seen=set();layer=0
    if len({len(objectives(i)) for i in pool})>1:
        raise ValueError('Incomparable missing ranking evidence')
    while pool and len(chosen)<limit:
        front=[]
        for idea in pool:
            a=objectives(idea)
            dominated=any(all(x>=y for x,y in zip(objectives(other),a)) and
                          any(x>y for x,y in zip(objectives(other),a)) for other in pool)
            if not dominated:front.append(idea)
        if not front:raise ValueError('Invalid ranking objectives')
        selected_front=select_diverse_ideas(front, limit=limit-len(chosen))
        for idea in selected_front:
            pool.remove(idea)
            chosen.append({**idea,'presentation_layer':layer,
                           'ranking_interpretation':'evidence_tradeoff_not_validated_best_outfit'})
            seen.update(idea['image_ids'][1:])
        # Do not pad to three with candidates dominated on every available
        # objective. Fewer supported ideas are preferable to a forced top three.
        break
    return chosen


def compare_assessments(a, b, priority):
    """Compare two purchases from observed evidence, never from a global score."""
    ba, bb = a['budget'], b['budget']
    pa, pb = ba.get('price'), bb.get('price')
    currency = ba.get('price_currency') or 'TND'
    same_currency = currency == (bb.get('price_currency') or 'TND')
    from .bo4_farah_budget import _exact_difference
    delta = None if pa is None or pb is None or not same_currency else str(_exact_difference(Decimal(pa), Decimal(pb)))
    feasible = lambda r: r.get('amount_difference') is not None and Decimal(r['amount_difference']) >= 0
    aa, ab = a.get('purchase_assessment') or {}, b.get('purchase_assessment') or {}
    ca = (a.get('candidate_source') or {}).get('category')
    cb = (b.get('candidate_source') or {}).get('category')
    category_known = bool(ca and cb)
    same_category = category_known and ca == cb
    category_criterion = {
        'status': 'same_category' if same_category else 'different_categories' if category_known else 'unknown',
        'a': ca, 'b': cb,
        'directly_comparable': same_category,
        'observation': ('Même catégorie déclarée ou détectée.' if same_category else
                        'Catégories différentes : les articles peuvent répondre à des besoins distincts.' if category_known else
                        'Catégorie inconnue pour au moins un article.')
    }
    identity_a = aa.get('exact_image_ids', [])
    identity_b = ab.get('exact_image_ids', [])
    identity = {
        'a_exact_image_ids': identity_a, 'b_exact_image_ids': identity_b,
        'status': 'same_verified_file_as_wardrobe' if identity_a or identity_b else 'not_verified',
        'observation': ('Une image identique à une pièce fournie a été vérifiée ; cela ne prouve pas l’identité du produit physique.'
                        if identity_a or identity_b else
                        'Aucune identité de produit entre les deux photos ou avec la garde-robe n’a été vérifiée.')
    }
    budget_criterion = {
        'a_status': ba.get('status', 'unknown'), 'b_status': bb.get('status', 'unknown'),
        'difference_a_minus_b': delta, 'currency': currency if same_currency else None,
        'observation': ('Prix inconnu pour au moins un article.' if delta is None else
                        f'Écart de prix : {abs(Decimal(delta))} {currency}.' if Decimal(delta) else 'Même prix indiqué pour les deux articles.')
    }
    visual = {'status': 'observed_attributes' if aa.get('attributes') and ab.get('attributes') else 'unknown',
              'differences': [], 'observation': 'Les attributs visuels ne prouvent pas à eux seuls une redondance.'}
    redundancy = {'a': 'unknown', 'b': 'unknown', 'observation': 'La catégorie, la couleur ou la coupe seules ne suffisent pas à établir un doublon.'}
    complementarity = {'status': 'not_evaluated',
                       'observation': 'Le nombre de tenues proposées indique une disponibilité de compositions, pas leur qualité ni une polyvalence prouvée.'}
    for field, label in ATTRIBUTES.items():
        left = next((e for e in aa.get('attributes', []) if e.get('attribute') == field), {})
        right = next((e for e in ab.get('attributes', []) if e.get('attribute') == field), {})
        lv, rv = left.get('candidate_value'), right.get('candidate_value')
        if lv is not None and rv is not None:
            if lv != rv:
                visual['differences'].append({'attribute': field, 'label': label, 'a': lv, 'b': rv})
            else:
                visual['differences'].append({'attribute': field, 'label': label, 'a': lv, 'b': rv, 'same': True})
    if identity_a:
        redundancy['a'] = 'same_verified_image_in_wardrobe'
    if identity_b:
        redundancy['b'] = 'same_verified_image_in_wardrobe'
    if same_category and not identity_a and not identity_b:
        redundancy['observation'] = 'Même catégorie, mais aucun doublon de produit n’est établi.'
    criteria = {'budget': budget_criterion, 'category_function': category_criterion,
                'visual_difference': visual, 'identity': identity,
                'redundancy': redundancy, 'complementarity': complementarity,
                'compatibility': {
                    'a': (a.get('compatibility') or {}).get('status', 'unknown'),
                    'b': (b.get('compatibility') or {}).get('status', 'unknown'),
                    'observation': 'Le ranker FITB reste une utilité de classement candidat-contexte, pas une probabilité d’achat.'
                }}
    if ba.get('status') == 'exceeded' and feasible(bb):
        conclusion = 'B respecte le budget déclaré tandis que A le dépasse ; cela ne suffit pas à recommander B pour les autres critères.'
    elif bb.get('status') == 'exceeded' and feasible(ba):
        conclusion = 'A respecte le budget déclaré tandis que B le dépasse ; cela ne suffit pas à recommander A pour les autres critères.'
    elif ba.get('status') == bb.get('status') == 'exceeded':
        conclusion = 'Les deux articles dépassent le budget déclaré.'
    else:
        conclusion = 'Aucun meilleur achat établi : les critères observables ne déterminent pas un gagnant global.'
    focus = {'budget':'Privilégiez la marge financière réellement disponible.',
             'novelty':'Comparez les différences que vous avez confirmées, sans confondre nouveauté et utilité.',
             'outfits':'Essayez les compositions proposées : leur accord reste à vérifier.',
             'replacement':'Indiquez quelle pièce vous souhaitez remplacer avant de conclure.'}
    insights=[]
    preferred=None
    if delta is not None:
        difference=Decimal(delta)
        if difference == 0:
            insights.append('Même prix indiqué pour les deux articles.')
        else:
            cheaper='A' if difference < 0 else 'B'
            insights.append(f'{cheaper} coûte {difference.copy_abs()} {currency} de moins.')
            if priority == 'budget' and feasible(ba) and feasible(bb):
                preferred=cheaper
                conclusion=f'Pour préserver votre budget, choisissez {cheaper} : {difference.copy_abs()} {currency} économisés.'
    if priority == 'budget' and ba.get('status') == 'exceeded' and feasible(bb):
        preferred='B'
        conclusion=f'Écartez A (premier article) : dépassement de {ba.get("overrun")} {currency}. B laisse {bb["amount_difference"]} {currency} disponibles.'
    elif priority == 'budget' and bb.get('status') == 'exceeded' and feasible(ba):
        preferred='A'
        conclusion=f'Écartez B : dépassement de {bb.get("overrun")} {currency}. A laisse {ba["amount_difference"]} {currency} disponibles.'
    for field,label in ATTRIBUTES.items():
        left=next((e for e in aa.get('attributes',[]) if e['attribute']==field),{})
        right=next((e for e in ab.get('attributes',[]) if e['attribute']==field),{})
        if left.get('candidate_value') and right.get('candidate_value'):
            lv,rv=left['candidate_value'],right['candidate_value']
            origin='Détection visuelle' if any(e.get('source')=='automatic_visual_estimate' for e in (left,right)) else 'Vos indications'
            if lv != rv:
                insights.append(f'{origin} — {label} : A {lv} ; B {rv}.')
            elif field=='color':
                insights.append(f'{origin} — même couleur : {lv}.')
            if left.get('status')=='new_in_snapshot' and right.get('status')=='represented':
                insights.append(f'A apporte une différence de {label} ; celle de B est déjà représentée.')
                if field=='color' and priority=='novelty' and ba.get('status')!='exceeded' and bb.get('status')!='exceeded':
                    preferred='A'
                    conclusion=f'Pour ajouter une couleur différente, A se distingue : {lv}, contre {rv} déjà présent dans votre sélection.'
            elif right.get('status')=='new_in_snapshot' and left.get('status')=='represented':
                insights.append(f'B apporte une différence de {label} ; celle de A est déjà représentée.')
                if field=='color' and priority=='novelty' and ba.get('status')!='exceeded' and bb.get('status')!='exceeded':
                    preferred='B'
                    conclusion=f'Pour ajouter une couleur différente, B se distingue : {rv}, contre {lv} déjà présent dans votre sélection.'
    if category_known and not same_category:
        insights.append(f'Catégories différentes : A {ca}, B {cb}. Elles ne sont pas nécessairement substituables.')
    for item in visual['differences']:
        if item.get('same'):
            insights.append(f"Même {item['label']} observée : {item['a']}.")
        else:
            insights.append(f"{item['label'].capitalize()} observée : A {item['a']} ; B {item['b']}.")
    for letter,assessment in [('A',aa),('B',ab)]:
        if assessment.get('exact_image_ids'):
            insights.append(f'{letter} : une image identique figure dans les vêtements fournis ; ce n’est pas une preuve de doublon physique.')
    if aa.get('idea_count') or ab.get('idea_count'):
        insights.append(f"Disponibilité de compositions : A {aa.get('idea_count',0)} ; B {ab.get('idea_count',0)}. Ce nombre n'est pas un score de polyvalence.")
    if priority in ('novelty', 'outfits') and not preferred:
        conclusion = ('Aucune préférence déterminée : les différences observées ne suffisent pas à établir la nouveauté.'
                      if priority == 'novelty' else
                      'Aucune préférence déterminée : les compositions disponibles ne mesurent pas la qualité des tenues.')
    if priority == 'replacement' and not preferred:
        conclusion = ('Aucune préférence déterminée : indiquez la fonction ou la pièce à remplacer pour comparer la substituabilité.')
    if category_known and not same_category and priority in ('novelty', 'outfits', 'replacement'):
        preferred = None
        conclusion = 'Pas de gagnant déterminable : les catégories sont différentes et le besoin déclaré ne permet pas de conclure à une substitution.'
    if not preferred and insights and ba.get('status') != 'exceeded' and bb.get('status') != 'exceeded':
        focus[priority]='Choisissez la différence qui répond à votre besoin ; aucun avantage global établi.'
    equivalent = (preferred is None and same_category and delta == '0' and
                  visual['status'] == 'observed_attributes' and
                  all(item.get('same') for item in visual['differences']))
    if equivalent:
        conclusion = 'Options équivalentes selon les critères observables ; aucune différence déterminante n’a été établie.'
    return {'a':a,'b':b,'price_difference_a_minus_b':delta,'currency':currency if same_currency else None,
            'priority':priority,'conclusion':conclusion,'next_action':focus[priority],
            'winner':None,'preferred_for_priority':preferred,'insights':insights,
            'global_score':None,'price_source':'user_entered','criteria':criteria,
            'verdict_status':'option_a' if preferred == 'A' else 'option_b' if preferred == 'B' else
            'equivalent' if equivalent else 'insufficient_or_not_comparable'}
