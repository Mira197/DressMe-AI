"""Deterministic French purchase explanation built only from BO4 observations."""

def customer_summary(decision, budget, resemblance, compatibility, assessment, exact_matches, decision_source='policy_fallback'):
    """Presentation only: retain the actual verdict and all technical evidence elsewhere."""
    import re
    technical = re.compile(r'Groq|LangGraph|CLIP|Qdrant|Type.?Aware|Polyvore|cosin|logit|embedding|bo4_farah_|not_evaluated|insufficient_information|moteur|conservat|\bPrice\b|Compatibility remains|No evaluated|remaining amount', re.I)
    sentences = re.split(r'(?<=[.!?])\s+', decision['explanation'].strip())
    public = [sentence for sentence in sentences if not technical.search(sentence)]
    if decision_source!='llm_agent':
        # Policy reports use English engineering explanations. Render their known
        # facts in French instead of leaking those internal strings to shoppers.
        public=[]
        if decision['recommendation']=='buy':
            public=['Selon vos confirmations, cet achat répond à votre besoin et respecte votre budget.']
        elif decision['recommendation']=='skip' and budget.get('status')!='exceeded':
            public=['Vous avez signalé un recouvrement inutile avec les vêtements que vous possédez.']
    if not public:
        public = ([f"Le prix dépasse votre budget de {budget['overrun']} TND."] if budget.get('status')=='exceeded'
                  else ["Votre budget permet cet achat.","Nous manquons d’informations pour confirmer son intérêt."]
                  if budget.get('status')=='affordable' else ["Indiquez le prix et votre budget pour préciser ce choix."])
    # Never display raw numerical retrieval measurements from free model text.
    public = [re.sub(r'\(?\b0[.,]\d{3,}\b\)?', '', sentence).strip() for sentence in public[:2]]
    if exact_matches:
        wardrobe = "Cette photo figure déjà parmi vos vêtements. L’identité du produit reste à confirmer."
    elif resemblance.get('matches'):
        wardrobe = "Comparez cette pièce avec vos vêtements ci-dessous : la ressemblance ne suffit pas à établir un achat en double."
    elif resemblance.get('status')=='no_comparable_items':
        wardrobe = "Aucune pièce de même catégorie dans les vêtements fournis."
    elif resemblance.get('status') in ('empty_wardrobe','wardrobe_unavailable'):
        wardrobe = "Ajoutez vos vêtements pour voir ce que cet achat apporte."
    else:
        wardrobe = "La comparaison de vos vêtements est indisponible pour le moment."
    count=assessment.get('idea_count',0)
    if count:
        outfits=("Une idée de tenue à essayer ; son accord reste à confirmer." if count==1
                 else f"{count} idées de tenues à essayer ; leur accord reste à confirmer.")
        compared=[idea for idea in assessment.get('outfit_ideas',[]) if idea.get('ranking_evaluated')
                  and (idea.get('candidate_count') or 0)>1 and idea.get('ranking_comparison')=='same_context_candidates']
        if compared:
            if compared[0].get('candidate_rank')==1:
                outfits="Cette pièce arrive en tête des options comparées avec cette tenue. Une idée à essayer, sans garantie d’accord."
            elif compared[0].get('candidate_rank'):
                outfits="Une pièce que vous possédez ressort devant celle-ci avec cette tenue. Comparez les deux associations avant de choisir."
    elif compatibility.get('status') in ('ranked','evaluated'):
        outfits="Les options de votre tenue ont été comparées ; leur accord reste à confirmer."
    else:
        outfits="Nous n’avons pas assez de pièces pour confirmer une tenue."
    return {'explanation':' '.join(public),'wardrobe':wardrobe,'outfits':outfits}


def shopping_summary(budget, redundancy, compatibility, exact_matches):
    """Consumer wording, without thresholds, inferred attributes or a buy policy."""
    currency = budget.get('price_currency') or 'TND'
    if budget.get('status') == 'exceeded':
        budget_text = f"{budget['overrun']} {currency} au-delà de votre budget."
        headline = f"Cet achat dépasse le budget de {budget['overrun']} {currency}."
        advice = "Revoyez le montant disponible avant de poursuivre cet achat."
    elif budget.get('status') == 'affordable':
        budget_text = f"{budget['amount_difference']} {currency} disponibles après achat."
        headline = f"Il vous resterait {budget['amount_difference']} {currency} après cet achat."
        advice = "Choisissez les vêtements avec lesquels vous comptez porter cet article pour examiner la tenue."
    else:
        budget_text = "Renseignez le prix et votre budget pour vérifier le montant disponible."
        headline = "Complétons les informations utiles à votre choix."
        advice = "Ajoutez les informations manquantes avant de vous décider."
    if exact_matches:
        wardrobe_text = "La même image figure aussi dans votre sélection personnelle. Cela ne prouve pas que le produit est identique."
        if budget.get('status') != 'exceeded':
            headline = "Cette photo figure déjà parmi vos vêtements."
            advice = "Vérifiez si cette photo représente un vêtement déjà possédé avant d'acheter."
    elif redundancy.get('matches'):
        count=len(redundancy['matches'])
        wardrobe_text = f"{count} vêtement(s) comparable(s) ont été examinés. Le premier affiché est le plus ressemblant de cette sélection, sans preuve d'achat en double."
        if budget.get('status') != 'exceeded':
            advice = "Ouvrez la comparaison avec ce vêtement : vérifiez les détails visibles et si le nouvel article répond à un autre usage."
    elif redundancy.get('status') == 'no_comparable_items':
        wardrobe_text = "Aucun vêtement fourni ne partage la catégorie déclarée du produit."
    elif redundancy.get('status') in ('wardrobe_unavailable', 'empty_wardrobe'):
        wardrobe_text = "Ajoutez vos vêtements pour comparer cet achat à ce que vous possédez."
        if budget.get('status') != 'exceeded':
            advice = "Ajoutez au moins une photo d'un vêtement comparable que vous possédez avant de conclure sur l'intérêt de cet achat."
    else:
        wardrobe_text = "La comparaison visuelle n'est pas disponible pour cette analyse."
    context_text = ("Une comparaison indicative est disponible. L'accord de la tenue reste à confirmer."
                    if compatibility.get('status') == 'completed' else
                    "Choisissez les vêtements que vous comptez porter ensemble. Leur accord reste à confirmer.")
    if compatibility.get('status') in ('evaluated','ranked') and compatibility.get('evaluation_scope') == 'held_out_polyvore_fitb':
        context_text = "Votre tenue a été examinée par le modèle appris sur des tenues. Ce résultat ne garantit pas son adéquation à l'occasion."
    if compatibility.get('reason') == 'candidate_image_in_context':
        context_text = "La photo du produit est aussi dans la tenue sélectionnée. Retirez-la de la tenue pour obtenir une comparaison utile."
    elif compatibility.get('reason') == 'context_images_and_categories_required':
        context_text = "Précisez la catégorie des vêtements choisis pour examiner la tenue."
    return dict(headline=headline, budget=budget_text, wardrobe=wardrobe_text,
                outfit=context_text, advice=advice)


def build_advice(decision, budget, redundancy, compatibility, missing):
    """Explain observed evidence without turning visual scores into predictions."""
    sections = []
    if budget.get("status") == "affordable":
        sections.append(
            f"Le prix de {budget.get('price')} {budget.get('price_currency') or 'TND'} "
            f"respecte le budget : il resterait {budget.get('amount_difference')} "
            f"{budget.get('price_currency') or 'TND'}."
        )
    elif budget.get("status") == "exceeded":
        sections.append(
            f"Le prix dépasse le budget déclaré de {budget.get('overrun')} "
            f"{budget.get('price_currency') or 'TND'}."
        )
    else:
        sections.append("Le prix ou le budget n'est pas suffisamment renseigné pour conclure.")

    matches = redundancy.get("matches", [])
    if matches:
        best = matches[0]
        sections.append(
            f"La comparaison visuelle CLIP avec {redundancy.get('comparable_count', len(matches))} "
            f"article(s) de même catégorie donne un meilleur cosinus de "
            f"{best['cosine_similarity']:.4f}. Cela indique une ressemblance visuelle, "
            "sans confirmer une identité de produit ni un doublon commercial."
        )
    elif redundancy.get("status") == "no_comparable_items":
        sections.append("Aucun article de garde-robe de catégorie comparable n'a été mesuré.")
    else:
        sections.append("La redondance visuelle n'a pas pu être mesurée avec les données disponibles.")

    if compatibility.get("status") in ("evaluated","ranked") and compatibility.get("evaluation_scope") == "held_out_polyvore_fitb":
        sections.append("La tenue a été examinée par le modèle appris sur Polyvore. Son classement ne garantit ni l'accord stylistique ni l'adéquation à l'occasion.")
    elif compatibility.get("status") == "completed":
        score = compatibility.get("exploratory_context_similarity")
        sections.append(
            f"Une analyse visuelle exploratoire CLIP de la tenue a été réalisée "
            f"(cosinus contexte : {score:.4f}). Il s'agit d'une similarité "
            "exploratoire, pas d'une compatibilité vestimentaire validée."
        )
    elif compatibility.get("status") == "insufficient_context":
        sections.append("Sélectionnez au moins un article avec image et catégorie pour explorer une tenue.")
    else:
        sections.append("La compatibilité spécialisée n'est pas évaluée ; la baseline exploratoire est indisponible.")

    if decision == "buy":
        sections.append("Achat conseill\u00e9 selon vos confirmations explicites et le budget calcul\u00e9 ; aucun score ML ne garantit ce choix.")
    elif decision == "skip":
        sections.append("Décision actuelle : achat déconseillé en raison d'une contrainte vérifiée.")
    else:
        sections.append("Décision actuelle : informations insuffisantes pour recommander l'achat.")
    if missing:
        sections.append("Informations manquantes ou indisponibles : " + ", ".join(missing) + ".")
    sections.append("Prochaine action prudente : vérifier les informations manquantes et comparer la coupe et l'usage avant achat.")
    return "\n\n".join(sections)
