# BO1 Aya — comparaison CLIP sur une photographie réelle

Expérience hors ligne sur `bo1_aya_veste_noire.png` (782 × 792 px), avec les poids déjà présents de `openai/clip-vit-base-patch32`. L'image source reste hors du dépôt. Aucun service BO1, seuil, modèle, frontend ou stockage n'a été modifié par l'expérience. Script reproductible : `bo1_aya_prompt_experiment.py`.

Annotations fournies : `jacket`, `black`, `solid`, manches `long`, fermeture `zipper`, style `casual` (subjectif), saison `unknown`. Les scores ci-dessous sont des cosinus entre embeddings unitaires, **pas des probabilités**. La marge est le score du premier moins celui du deuxième candidat. « Correct » ne signifie pas une précision mesurée : il n'y a qu'une photo.

## Baseline : pipeline BO1 actuel, image entière

| Attribut / référence | Top-3 cosinus actuel | Marge | Sortie effective | Comparaison à l'annotation |
| --- | --- | ---: | --- | --- |
| Catégorie / jacket | jacket .2970 · blazer .2700 · coat .2687 | .0270 | `jacket`, marqué ambigu ; React ne préremplit pas | Top-1 correct, champ vide |
| Couleur / black | black .2760 · gray .2684 · brown .2578 | .0076 | Unknown | Top-1 correct, abstention |
| Style / casual | sporty .2545 · streetwear .2539 · casual .2517 | .0006 | Unknown | Top-1 incorrect ; interprétation subjective |
| Saison / unknown | autumn .2662 · spring .2574 · winter .2566 | .0088 | Unknown | Abstention appropriée |
| Motif / solid | solid .2544 · polka_dot .2250 · checked .2218 | .0294 | Unknown | Top-1 correct, abstention |
| Manches / long | long .2686 · short .2474 · sleeveless .2212 | .0212 | Unknown | Top-1 correct, abstention |
| Fermeture / zipper | zipper .2687 · buttons .2677 · pullover .2612 | .0010 | Unknown | Top-1 correct mais quasi ex æquo |

Les seuils actuels de marge (`color=.025`, `style=.04`, `season=.07`, `pattern=.04`, `sleeve_length=.05`, `closure=.06`) sont des heuristiques non calibrées. **Ils n'ont pas été changés.** La catégorie utilise en plus une liste de paires intrinsèquement ambiguës ; `jacket`/`blazer` y figure, ce qui conduit l'interface à vider le champ malgré `jacket` premier.

### Diagnostic couleur sur cette image précise

Les quatre coins conduisent à un fond estimé RGB `(250, 250, 250)`. Parmi 2 304 pixels centraux échantillonnés, 2 106 sont retenus comme distincts du fond (91,4 %) ; parmi ceux-ci, 1 986 sont classés noirs, 112 gris et 8 blancs. Le noir représente **94,3 % des pixels retenus**. La séparation couleur/fond fonctionne donc sur cette photo ; l'hypothèse d'un vêtement noir supprimé comme fond est **réfutée pour ce cas**, mais reste plausible pour une image à fond noir. Ici, l'abstention couleur vient de la marge CLIP noir–gris `.0076`, inférieure à `.025`.

## Prompts vestimentaires complets et recadrages expérimentaux

Chaque candidat reçoit deux formulations complètes ; le score indiqué est leur cosinus moyen. La catégorie utilisée dans les descriptions est le Top-1 de la baseline (`jacket`), **pas une étiquette fournie au classificateur**. Aucune règle d'abstention n'est appliquée à ces variantes expérimentales : il s'agit de classements bruts, non de propositions validées.

`Image entière` : photographie originale. `Vêtement approximatif` : boîte de contraste avec le fond clair `(15,46,751,708)`, sélectionnant 57,3 % des pixels pour calculer la boîte ; ce **n'est pas un masque de vêtement**. `Centre/fermeture` : rectangle `(265,134,516,673)`, choisi pour étudier le détail central ; il n'est pas adapté à l'analyse des manches.

| Image et prompts | Attribut | Top-3 cosinus moyens | Marge | Top-1 face à l'annotation |
| --- | --- | --- | ---: | --- |
| Entière, conditionnés | Catégorie | jacket .2875 · blazer .2753 · coat .2698 | .0122 | Correct, marge plus faible que baseline |
| Entière, conditionnés | Couleur | black .3025 · gray .2889 · green .2739 | .0136 | Correct, marge plus grande que baseline |
| Entière, conditionnés | Style | sporty .2986 · casual .2976 · formal .2872 | .0010 | Incorrect / quasi ex æquo |
| Entière, conditionnés | Saison | summer .2867 · autumn .2866 · winter .2863 | .0001 | Aucun indice fiable ; un choix forcé serait injustifié |
| Entière, conditionnés | Motif | solid .2684 · striped .2540 · checked .2511 | .0144 | Correct, marge plus faible que baseline |
| Entière, conditionnés | Manches | long .2995 · short .2961 · sleeveless .2733 | .0034 | Correct, quasi ex æquo |
| Entière, conditionnés | Fermeture | pullover .2988 · open_front .2915 · zipper .2907 | .0073 | **Incorrect** |
| Vêtement approximatif, conditionnés | Catégorie | jacket .2898 · blazer .2818 · coat .2738 | .0080 | Correct, marge réduite |
| Vêtement approximatif, conditionnés | Couleur | black .3051 · gray .2854 · green .2736 | .0197 | Correct, meilleure marge couleur observée |
| Vêtement approximatif, conditionnés | Style | casual .2937 · sporty .2930 · formal .2882 | .0008 | Correct mais instable/subj. |
| Vêtement approximatif, conditionnés | Saison | summer .2844 · spring .2830 · winter .2822 | .0014 | Choix forcé injustifié |
| Vêtement approximatif, conditionnés | Motif | solid .2701 · striped .2557 · checked .2542 | .0144 | Correct |
| Vêtement approximatif, conditionnés | Manches | short .3009 · long .2972 · sleeveless .2828 | .0037 | **Incorrect** |
| Vêtement approximatif, conditionnés | Fermeture | open_front .2931 · pullover .2925 · zipper .2897 | .0006 | **Incorrect** |
| Centre/fermeture, conditionnés | Couleur | black .3077 · gray .2904 · brown .2858 | .0173 | Correct |
| Centre/fermeture, conditionnés | Motif | solid .2843 · checked .2792 · striped .2792 | .0050 | Correct mais faible marge |
| Centre/fermeture, conditionnés | Fermeture | zipper .3132 · pullover .3080 · open_front .3054 | .0052 | Correct, mais marge encore faible |

Les formulations ne sont pas interchangeables : sur l'image entière, les deux prompts `black jacket` donnent `.3080` et `.2970` ; les deux prompts `zipper` donnent `.2927` et `.2887`, alors que la paire `pullover` donne `.3044` et `.2932`. Sur le recadrage central, les deux prompts `zipper` donnent `.3139` et `.3125`. Ce contraste suggère que **l'échelle spatiale du détail** compte pour la fermeture ; il ne prouve pas qu'un recadrage central fonctionnera sur d'autres vêtements. Les cosinus absolus entre formulations/crops ne constituent pas une mesure de confiance calibrée : les classements et marges au sein d'une même comparaison sont plus informatifs.

## Conclusion expérimentale et suite nécessaire

- **Observé :** le noir est correctement isolé du fond clair et classé premier par CLIP, mais la règle de marge l'écarte. Les prompts conditionnés et le recadrage approximatif augmentent sa marge de `.0076` à `.0136` puis `.0197`, sans atteindre la règle actuelle `.025` et sans démontrer un gain généralisable.
- **Observé :** la baseline place `zipper` premier avec une marge de `.0010`. Les nouveaux prompts sur image entière et le recadrage approximatif se trompent ; seul le recadrage central remet `zipper` premier, marge `.0052`.
- **Observé :** le recadrage approximatif dégrade les manches (`short` premier). Une politique uniforme « recadrer toujours » serait prématurée. La saison reste non identifiable à partir de cette seule photo ; conserver `unknown` est approprié.
- **Hypothèses à tester :** meilleurs masques vestimentaires pour fonds complexes ; recadrages locaux pour détails de fermeture ; prompts conditionnés pour couleur. Aucun de ces gains n'est établi par une image unique.

Prochaine étape avant toute intégration : répéter les variantes sur des photos annotées variées (fonds clairs/sombres, cadrages et catégories différents), mesurer par attribut Top-1, Top-3, couverture des suggestions et exactitude parmi les suggestions émises ; séparer les photos utilisées pour choisir les formulations de celles réservées à l'évaluation. Ne pas régler les seuils sur cette photo de référence.
