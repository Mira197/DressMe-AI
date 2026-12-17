# Phase 3C — Audit du Catalogue Pilote v1

## Statistiques avant/apres nettoyage

| Metrique | v1 (pilote original) | v2 (nettoye + enrichi) |
|----------|---------------------|------------------------|
| Total vetements | 78 | 96 |
| Exclusions appliquees | - | 9 |
| Corrections article_type | - | 14 |
| Enrichissements ashraq | - | 27 |

## Distribution par categorie

| Categorie | v1 | v2 |
|-----------|----|----|
| tops | 26 | 26 |
| bottoms | 15 | 15 |
| outerwear | 20 | 20 |
| accessories | 6 | 18 |
| footwear | 2 | 17 |

## Garments exclus (9 en v1)

| garment_id | Nom | Dataset | Categorie | Raison |
|------------|-----|---------|-----------|--------|
| 900000010 | ribbed bralette bikini top | zooclaw | tops | Swimwear/Bikini |
| 900000014 | cote dazur printed bikini top | zooclaw | tops | Swimwear/Bikini |
| 900000022 | palm print swim shorts in brick red/white - size x | zooclaw | bottoms | Swimwear/Bikini |
| 111586001 | Shape Up 30 den 1p Tights | hm | bottoms | Hosiery/Tights |
| 123173001 | Control Top 50 den 1p Tights | hm | bottoms | Hosiery/Tights |
| 146730001 | 200 den 1p leggings | hm | bottoms | Hosiery/Tights |
| 148033001 | Nouvelle 1p Stay Up | hm | bottoms | Hosiery/Tights |
| 158340001 | Highwaist 30 den 1p Tights | hm | bottoms | Hosiery/Tights |
| 182909001 | Fleece 1 p tights | hm | bottoms | Hosiery/Tights |

## Corrections article_type

| garment_id | Nom | Dataset | Categorie | Ancien | Nouveau |
|------------|-----|---------|-----------|--------|---------|
| 900000003 | kathlen cropped cardigan | zooclaw | tops | tops | sweaters |
| 900000012 | lightweight georgette wide leg pant with | zooclaw | bottoms | tops | trousers |
| 900000023 | cropped trousers | zooclaw | bottoms | tops | trousers |
| 900000203 | cheri wedge | zooclaw | footwear | tops | heels |
| 900003125 | x aritzia ao boat shoe | zooclaw | footwear | tops | casual shoes |
| 900000386 | pam cropped cotton cardigan | zooclaw | outerwear | tops | sweaters |
| 900000395 | virgin wool bouclé vest | zooclaw | outerwear | tops | jackets |
| 900000477 | the bobbi cropped jacket - infinite flow | zooclaw | outerwear | tops | jackets |
| 900000632 | cotton-blend vest | zooclaw | outerwear | tops | jackets |
| 900000009 | bow tie small satin clutch | zooclaw | accessories | tops | clutches |
| 900000011 | buckle saddle mini bag | zooclaw | accessories | tops | handbags |
| 900000017 | carol top handle crescent shoulder bag | zooclaw | accessories | tops | handbags |
| 900000018 | misty jetties travel accessories pouch | zooclaw | accessories | tops | handbags |
| 300908002 | Freja Coat | hm | outerwear | jackets | coats |

## Enrichissement ashraq (nouveaux vetements)

| garment_id | Nom | Categorie | article_type | Genre | Couleur |
|------------|-----|-----------|-------------|-------|---------|
| 800059263 | Titan Women Silver Watch | accessories | watches | Women | silver |
| 800030039 | Skagen Men Black Watch | accessories | watches | Men | black |
| 800009204 | Puma Men Future Cat Remix SF Black Casual Sho | footwear | casual shoes | Men | black |
| 800048123 | Fossil Women Black Huarache Weave Belt | accessories | belts | Women | black |
| 800018653 | Fila Men Cush Flex Black Slippers | footwear | flip flops | Men | black |
| 800047957 | Murcia Women Blue Handbag | accessories | handbags | Women | blue |
| 800029928 | Police Men Black Dial Watch PL12889JVSB | accessories | watches | Men | black |
| 800047359 | Baggit Women Brown Handbag | accessories | handbags | Women | brown |
| 800017429 | CASIO G-Shock Men Black Digital Watch G-7710- | accessories | watches | Men | black |
| 800012967 | ADIDAS Men Spry M Black Sandals | footwear | sandals | Men | black |
| 800006842 | Timberland Unisex Rubber Sole Brush Shoe Acce | accessories | shoe accessories | Unisex | black |
| 800009036 | Buckaroo Men Flores Black Formal Shoes | footwear | formal shoes | Men | black |
| 800048311 | Pitaraa Women Bronze Beaded Bracelet | accessories | bracelet | Women | bronze |
| 800021977 | Murcia Women Casual Brown Handbag | accessories | handbags | Women | brown |
| 800039988 | Gas Men Europa White Shoes | footwear | casual shoes | Men | white |
| 800059051 | Carlton London Women Black & Gold Toned Flats | footwear | flats | Women | black |
| 800058183 | Rocky S Women White Handbag | accessories | handbags | Women | white |
| 800029742 | Kiara Women Teal Handbag | accessories | handbags | Women | teal |
| 800002886 | Catwalk Women Leather Brown Flats | footwear | flats | Women | brown |
| 800003168 | Nike Men's Incinerate MSL White Blue Shoe | footwear | sports shoes | Men | white |
| 800010268 | Clarks Men Hang Work Leather Black Formal Sho | footwear | formal shoes | Men | black |
| 800059435 | Arrow Men Black Formal Shoes | footwear | formal shoes | Men | black |
| 800022198 | Timberland Men Black Casual Shoes | footwear | casual shoes | Men | black |
| 800029570 | Vans Men Classic Slip-On Purple & Black Shoes | footwear | casual shoes | Men | purple |
| 800006628 | ADIDAS Men's Lowell White Silver Shoe | footwear | sports shoes | Men | white |
| 800026538 | ID Men Red Shoes | footwear | casual shoes | Men | red |
| 800049495 | Vans Men Khaki Shoes | footwear | casual shoes | Men | khaki |

Total final catalogue v2: **96 vetements**
Images disponibles: 96

## Conclusion

Le nettoyage et l'enrichissement ont permis d'obtenir un catalogue plus equilibre,
avec une couverture amelioree des chaussures et accessoires.
Les categories footwear et accessories sont desormais bien representees pour les tests de tenues completes.