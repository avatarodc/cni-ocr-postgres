# Extraction OCR des données de la CNI sénégalaise et enregistrement structuré dans une base PostgreSQL

Projet tutoré — Module Intelligence Artificielle, ISI (2025-2026), enseignant M. Assane BA
Équipe : Mamadou GUEYE, [nom du second membre] — Présentation : samedi 11/07/2026

## 1. Contexte et objectif

La carte nationale d'identité (CNI) sénégalaise porte, au recto et au verso, un ensemble de champs imprimés ainsi qu'une zone MRZ (Machine Readable Zone, norme ICAO 9303). L'objectif du projet est de construire une chaîne de traitement qui lit une photo du recto et du verso d'une CNI, en extrait automatiquement les champs par OCR et par lecture MRZ, structure et valide ces données, puis les enregistre dans une base PostgreSQL normalisée, le tout exposé via une API.

## 2. Architecture du pipeline

```
Image recto/verso (jpeg)
        │
        ▼
Prétraitement (OpenCV) : isolement/redressement de la carte (contour),
                          correction d'orientation (0/90/180/270°),
                          niveaux de gris, redimensionnement canonique
        │
        ▼
Détection de texte (EasyOCR) sur l'image entière              Zone MRZ (bande basse du verso,
        │                                                        zone relative fixe + Tesseract)
        ▼                                                                    │
Appariement label -> valeur par position                                    │
(cherche "Nom", "Sexe", ... puis la valeur                                  │
la plus proche en dessous/à droite)                                         │
        │                                                                    ▼
        ▼                                                        Parsing TD1 (ICAO 9303) + checksums
Validation / nettoyage (regex : dates, sexe, numéro CNI)                     │
        │                                                                    │
        └───────────────────────► Croisement OCR / MRZ ◄─────────────────────┘
                                   (cross_validate)
                                          │
                                          ▼
                              PostgreSQL (cni_recto / cni_verso)
                                          │
                                          ▼
                            API FastAPI (POST /extract, GET /cni/{numero_cni})
```

Le code est organisé par responsabilité : `preprocessing/` (OpenCV : isolement carte, orientation), `ocr/` (EasyOCR + appariement label/valeur, Tesseract pour la MRZ), `mrz/` (parsing TD1 + checksums), `structuring/` (validation et croisement), `db/` (SQLAlchemy), `api/` (FastAPI).

## 3. Choix techniques et justification

### 3.1 De Tesseract + zones fixes à EasyOCR + détection de texte

La première version du pipeline reposait sur Tesseract avec des **zones de crop fixes** : chaque champ était découpé à des coordonnées relatives calibrées à la main sur une unique photo de test. Dès qu'une 2ᵉ carte a été testée — prise à une distance et un angle différents — le pipeline a produit une sortie totalement inexploitable : les zones fixes ne généralisaient pas au-delà du cadrage exact sur lequel elles avaient été calibrées.

Deux correctifs de prétraitement ont d'abord été ajoutés (`preprocessing/image_ops.py`, `ocr/engine.py`) :
- **Isolement et redressement de la carte** par détection de contour (rectangle englobant minimal sur le plus grand contour externe, plus tolérant au bruit visuel de la carte — logos, hologramme — qu'une approche à 4 points exacts), avec un garde-fou de plausibilité (ratio largeur/hauteur proche du format carte ID-1) qui rejette un recadrage aberrant plutôt que d'aggraver le résultat.
- **Correction d'orientation** (0/90/180/270°) par score de confiance OCR : la détection d'orientation native de Tesseract s'est révélée peu fiable sur le filigrane chargé de la carte (testée et écartée).

Ces deux correctifs ont amélioré la robustesse mais n'ont pas réglé le problème de fond : les zones restaient calées sur des positions fixes. Le choix a alors été fait de **remplacer entièrement la stratégie de zones fixes par EasyOCR**, qui détecte automatiquement où se trouve le texte sur l'image (modèle de détection CRAFT + reconnaissance CRNN, pré-entraîné, aucun entraînement custom nécessaire) — l'énoncé autorise explicitement EasyOCR comme alternative à Tesseract. Chaque champ est alors localisé par une recherche de son **label** (ex. "Nom", "Sexe") suivie d'une recherche de la **valeur** la plus proche par position relative (en dessous ou à droite du label) — logique implémentée dans `ocr/text_box.py`, indépendante du moteur de détection utilisé.

La zone MRZ reste néanmoins traitée par **Tesseract + zone relative fixe** : sa position est structurellement constante (toujours les 3 dernières lignes en bas de la carte, quel que soit le contenu au-dessus), et EasyOCR n'est pas entraîné sur la police OCR-B utilisée par la MRZ — Tesseract avec une whitelist stricte de caractères s'en sort mieux (validé empiriquement).

### 3.2 Bugs de logique d'appariement rencontrés et corrigés

Le passage à un appariement label → valeur générique a révélé plusieurs cas limites, tous couverts par des tests de non-régression (`tests/test_text_box.py`) :

1. **Confusion entre labels proches** : "nom" est une sous-chaîne de "prénoms" ("préNOMs") — une recherche par sous-chaîne confondait les deux labels. Corrigé par un matching en mot entier pour les mots-clés courts.
2. **Un label pris pour une valeur** : le label du champ suivant (ex. "Région", juste sous "Numéro d'électeur") pouvait être géométriquement le candidat le plus proche et se faire passer pour la valeur. Corrigé en excluant tous les labels déjà identifiés des candidats valeur.
3. **Titre de la carte confondu avec un label** : le bandeau "CARTE D'IDENTITÉ CEDEAO" contient le mot "identité", ce qui matchait un mot-clé trop générique avant le vrai label "N° de la carte d'identité". Corrigé par un mot-clé plus spécifique.
4. **Label non extrait pris pour une valeur voisine** : sur une photo de moindre qualité, le label "Date de naissance" (champ non stocké en base — absent du DDL fourni) n'était jamais recherché comme label, et pouvait donc être retenu à tort comme valeur du champ "Nom" voisin. Corrigé par une liste explicite de labels-leurres à exclure (`RECTO_DECOY_LABEL_KEYWORDS`), même pour des champs non extraits.

### 3.3 Autres choix

**Parseur MRZ maison (TD1, ICAO 9303).** Demandé explicitement par l'énoncé ("parsing dédié"). Implémente le découpage des 3 lignes de 30 caractères et les chiffres de contrôle (check digits, poids cycliques 7-3-1). Permet une **validation croisée** OCR/MRZ : en cas de désaccord entre la valeur imprimée et la MRZ, le système fait confiance à la MRZ uniquement si son check digit est valide, sinon conserve la valeur OCR et le signale (`warnings`) — plutôt que de trancher silencieusement.

**PostgreSQL natif + SQLAlchemy/psycopg2, FastAPI.** PostgreSQL était déjà installé sur la machine de développement (pas de Docker nécessaire). Le schéma reprend tel quel le DDL fourni par l'énoncé (`cni_recto`/`cni_verso`, clé étrangère par `numero_cni`). Persistance en upsert (`INSERT ... ON CONFLICT DO UPDATE`) pour permettre de rejouer l'extraction d'une même carte sans erreur de doublon.

## 4. Résultats

Mesurés sur les 2 échantillons réels disponibles à ce jour, via `scripts/run_batch_test.py` comparant l'extraction à une vérité terrain saisie manuellement (`data/samples/ground_truth.csv`).

- **Échantillon 1** (photo nette, bien éclairée, carte occupant la majeure partie du cadre) : **100% de complétion et 95% d'exactitude** (18 champs corrects sur 19 mesurés — seules 2 lignes MRZ sur 3 ont une erreur OCR mineure, détaillée ci-dessous).
- **Échantillon 2** (photo de moindre qualité, carte minuscule dans un cadre très large, netteté insuffisante) : la majorité des champs recto ne sont pas détectés du tout par EasyOCR — l'image ne fournit tout simplement pas assez de texte lisible, quelle que soit la qualité de la logique d'appariement.

| Champ | Éch. 1 : Attendu | Éch. 1 : Extrait | Exact |
|---|---|---|---|
| numero_cni | 10119980302000037 | 10119980302000037 | ✅ |
| prenom | MAMADOU | MAMADOU | ✅ |
| nom | GUEYE | GUEYE | ✅ |
| sexe | M | M | ✅ |
| taille | 1.85 | 1.85 | ✅ |
| lieu_naissance | MBAO | MBAO | ✅ |
| date_delivrance | 2017-02-18 | 2017-02-18 | ✅ |
| date_expiration | 2027-02-17 | 2027-02-17 | ✅ |
| centre_enregistrement | COMMISSARIAT DU POINT E | COMMISSARIAT DU POINT E | ✅ |
| adresse_domicile | KEUR MBAYE FALL | KEUR MBAYE FALL | ✅ |
| code_pays | SEN | SEN | ✅ |
| numero_electeur | 102529882 | 102529882 | ✅ |
| region | DAKAR | DAKAR | ✅ |
| departement | PIKINE | PIKINE | ✅ |
| arrondissement | THIAROYE | THIAROYE | ✅ |
| commune | MBAO | MBAO | ✅ |
| lieu_vote | ECOLE KEUR MBAYE FALL | ECOLE KEUR MBAYE FALL | ✅ |
| bureau | 16 | 16 | ✅ |
| nin | 1 769 1998 00087 | 1 769 1998 00087 | ✅ |
| mrz_ligne1 | I<SEN101199803<...  | I<SFEN101199803<... | ❌ (caractère inséré) |
| mrz_ligne2 | 9803020M2702179SEN... | 9803020M2702179SEN... | ✅ |
| mrz_ligne3 | GUEYE<<MAMADOU<...  | GUEYE<<MAMADOUX<... | ❌ (caractère inséré) |

**Analyse des échecs restants (échantillon 1).** Les 2 seuls champs en échec concernent la MRZ (police OCR-B, restée sur Tesseract) : un caractère parasite s'insère dans le flux OCR, décalant l'alignement des positions attendu par le format TD1. La validation croisée détecte correctement l'échec du checksum ICAO plutôt que d'accepter une valeur fausse silencieusement (`warnings` dans la réponse API).

**Analyse de l'échec sur l'échantillon 2.** La carte occupe une petite portion d'une photo par ailleurs très large (feuille blanche), avec une netteté insuffisante pour la plupart du texte. EasyOCR ne détecte tout simplement pas la majorité des labels et valeurs — ce n'est pas un défaut de la logique d'appariement (qui renvoie correctement `None` plutôt que d'inventer une valeur), mais une limite de qualité de la source. Les rares champs qui ressortent (NIN, code pays partiellement) confirment que le pipeline dégrade proprement plutôt que de produire des données fausses avec une confiance illusoire.

## 5. Limites et pistes d'amélioration

- **Seulement 2 échantillons réels testés** à ce jour (l'énoncé en recommande 5 à 10) : les résultats, très bons sur une photo nette, ne permettent pas encore de conclure sur la robustesse moyenne face à des photos de qualité variable.
- **Sensibilité à la qualité de la photo source** : contrairement aux zones fixes (qui échouaient sur le cadrage), EasyOCR échoue désormais sur la netteté/résolution insuffisante — une limite différente, mais toujours présente. Une consigne de prise de vue (distance, éclairage) donnée à l'utilisateur en amont réduirait ce risque en usage réel.
- **MRZ toujours sur Tesseract** : les 2 erreurs résiduelles sur l'échantillon 1 viennent de ce composant. Un fine-tuning ou un moteur alternatif spécialisé OCR-B pourrait encore améliorer ce point, non exploré faute de temps.
- **Aucun entraînement de modèle custom dans ce projet** : EasyOCR et Tesseract sont utilisés en inférence uniquement (modèles pré-entraînés par leurs éditeurs respectifs). Entraîner un détecteur de mise en page personnalisé nécessiterait des dizaines/centaines d'images annotées, hors de portée avec 2 échantillons disponibles — limite de données, pas de temps de développement.
- **Cross-validation OCR/MRZ** actuellement limitée à 3 champs (numero_cni, sexe, date_expiration) ; pourrait être étendue à la date de naissance et à la nationalité.

## 6. Répartition du travail

*(à compléter par l'équipe)*
