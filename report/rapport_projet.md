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
Détection de texte (EasyOCR) sur l'image entière              Localisation dynamique de la bande MRZ
        │                                                      (à partir des boîtes EasyOCR ressemblant
        ▼                                                       à du texte MRZ) puis lecture Tesseract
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

La zone MRZ reste traitée par **Tesseract** pour la reconnaissance des caractères (EasyOCR n'est pas entraîné sur la police OCR-B utilisée par la MRZ ; Tesseract avec une whitelist stricte s'en sort mieux, validé empiriquement) — mais sa **localisation** est elle aussi devenue dynamique (`ocr/verso.py::_locate_mrz_band`) plutôt qu'une zone relative fixe. Une zone fixe a d'abord semblé raisonnable (la MRZ occupe toujours les 3 dernières lignes en bas de la carte), mais elle s'est révélée fragile dès qu'une photo mettait en défaut l'isolement automatique de la carte : la bande attendue tombait alors sur du texte quelconque, ou sur du vide. La bande MRZ est donc désormais localisée à partir des boîtes détectées par EasyOCR qui *ressemblent* à de la MRZ (composées uniquement de A-Z/0-9/`<`, contenant au moins 2 chiffres ou `<` — ce qui exclut une phrase normale toute en majuscules, ex. "PERSONNE NON INSCRITE SUR LE FICHIER ELECTORAL", présente telle quelle sur certaines cartes), avec la bande étendue jusqu'au bas de l'image plutôt que bornée strictement : EasyOCR détecte souvent seulement 1 ou 2 des 3 lignes MRZ (la ligne du milieu, dense en chiffres sans mots repérables, est fréquemment ratée), et border la bande sur les seules lignes reconnues couperait les lignes manquantes.

### 3.2 Bugs de logique d'appariement rencontrés et corrigés

Le passage à un appariement label → valeur générique a révélé plusieurs cas limites, tous couverts par des tests de non-régression (`tests/test_text_box.py`) :

1. **Confusion entre labels proches** : "nom" est une sous-chaîne de "prénoms" ("préNOMs") — une recherche par sous-chaîne confondait les deux labels. Corrigé par un matching en mot entier pour les mots-clés courts.
2. **Un label pris pour une valeur** : le label du champ suivant (ex. "Région", juste sous "Numéro d'électeur") pouvait être géométriquement le candidat le plus proche et se faire passer pour la valeur. Corrigé en excluant tous les labels déjà identifiés des candidats valeur.
3. **Titre de la carte confondu avec un label** : le bandeau "CARTE D'IDENTITÉ CEDEAO" contient le mot "identité", ce qui matchait un mot-clé trop générique avant le vrai label "N° de la carte d'identité". Corrigé par un mot-clé plus spécifique.
4. **Label non extrait pris pour une valeur voisine** : sur une photo de moindre qualité, le label "Date de naissance" (champ non stocké en base — absent du DDL fourni) n'était jamais recherché comme label, et pouvait donc être retenu à tort comme valeur du champ "Nom" voisin. Corrigé par une liste explicite de labels-leurres à exclure (`RECTO_DECOY_LABEL_KEYWORDS`), même pour des champs non extraits.
5. **Chevauchement de boîtes adjacentes** : la boîte EasyOCR d'un label inclut parfois une marge basse (descendantes de police) qui chevauche de 1 à 2% la ligne suivante — un seuil de tolérance à 0% ratait alors des valeurs pourtant correctement positionnées (ex. le numéro de carte, juste sous son label). Corrigé par une tolérance de chevauchement (`vertical_overlap_tolerance`).
6. **Confusion entre phrase normale et ligne MRZ** : lors du passage à une localisation dynamique de la bande MRZ (§3.1), le premier critère retenu ("texte composé uniquement de A-Z/0-9/`<`") acceptait aussi une phrase ordinaire toute en majuscules présente sur certaines cartes ("PERSONNE NON INSCRITE SUR LE FICHIER ELECTORAL"), qui ne contient par définition ni chiffre ni `<`. Corrigé en exigeant au moins 2 chiffres ou `<`.
7. **Champ MRZ traité comme substituable au champ imprimé complet** : le champ MRZ `numero_document` fait 9 caractères (largeur fixe ICAO TD1), alors que le numéro imprimé sur la CNI sénégalaise en fait 17-18 — la MRZ encode systématiquement les 9 premiers chiffres du numéro complet, jamais le numéro complet. `cross_validate` remplaçait à tort la valeur OCR complète (correcte) par ce préfixe tronqué dès que son checksum était valide. Corrigé en comparant les deux valeurs en préfixe plutôt qu'en égalité stricte, et en ne remplaçant plus jamais l'OCR par la MRZ pour ce champ (seulement l'inverse, pour compléter un OCR manquant).

### 3.3 Autres choix

**Parseur MRZ maison (TD1, ICAO 9303).** Demandé explicitement par l'énoncé ("parsing dédié"). Implémente le découpage des 3 lignes de 30 caractères et les chiffres de contrôle (check digits, poids cycliques 7-3-1). Permet une **validation croisée** OCR/MRZ : en cas de désaccord entre la valeur imprimée et la MRZ, le système fait confiance à la MRZ uniquement si son check digit est valide, sinon conserve la valeur OCR et le signale (`warnings`) — plutôt que de trancher silencieusement.

**PostgreSQL natif + SQLAlchemy/psycopg2, FastAPI.** PostgreSQL était déjà installé sur la machine de développement (pas de Docker nécessaire). Le schéma reprend tel quel le DDL fourni par l'énoncé (`cni_recto`/`cni_verso`, clé étrangère par `numero_cni`). Persistance en upsert (`INSERT ... ON CONFLICT DO UPDATE`) pour permettre de rejouer l'extraction d'une même carte sans erreur de doublon.

## 4. Résultats

Mesurés sur les 4 échantillons réels disponibles à ce jour (4 cartes différentes, qualités de photo variées), via `scripts/run_batch_test.py` comparant l'extraction à une vérité terrain saisie manuellement (`data/samples/ground_truth.csv`).

**Résultat global : 87% de complétion, 70% d'exactitude** sur 67 champs mesurés au total.

| Échantillon | Qualité photo | Résultat |
|---|---|---|
| 1 (Gueye) | Nette, bien cadrée | **100% exact** — tous les champs recto/verso/MRZ corrects, zéro avertissement |
| 2 (Ndiaye, v1) | Faible netteté, carte minuscule dans un grand cadre | Recto largement incomplet (texte illisible pour EasyOCR) ; MRZ néanmoins quasi parfaite grâce à la localisation dynamique |
| 3 (Diop) | Nette | Recto quasi parfait (1 chiffre manqué sur le numéro de carte) ; MRZ quasi parfaite ; champs électoraux absents (carte "non inscrite au fichier électoral", normal) |
| 4 (Ndiaye, v2 — même carte que l'éch. 2, photo bien recadrée) | Nette | Recto quasi parfait ; MRZ mal localisée (voir limite ci-dessous) |

**Écarts observés (hors nul), la plupart mineurs (ponctuation/espacement, pas des erreurs de fond) :**
- `mrz_ligne3` : caractère de remplissage (`<`) en nombre légèrement différent sur 3 des 4 échantillons — négligeable pour le parsing TD1 (tolérant, voir §3.3).
- `centre_enregistrement` : abréviation lue sans le point ("COMM DE DIEUPPEUL" au lieu de "COMM. DE DIEUPPEUL"), ou confusion de glyphe ("ROLICE" au lieu de "POLICE").
- `numero_cni` (échantillon 3) : dernier chiffre non capté par la boîte EasyOCR (17 chiffres attendus, 16 lus) — miss de détection, pas un problème d'appariement label/valeur.
- Échantillon 2 : la plupart des champs recto (prénom, nom, taille, dates, adresse) ne sont pas détectés du tout par EasyOCR — l'image ne fournit tout simplement pas assez de texte lisible, quelle que soit la qualité de la logique d'appariement.

**Limite connue restante — MRZ de l'échantillon 4.** Sur cet échantillon, la MRZ est mal localisée : le recadrage de secours appliqué quand l'isolement automatique de la carte échoue (`_crop_to_text_bounds`, cf. §3.1) tronque parfois la zone MRZ *avant même* que sa localisation dynamique ait une chance de s'exécuter — si la toute première passe EasyOCR (sur l'image encore non recadrée) ne détecte quasiment rien dans cette zone, le recadrage de secours n'y réserve pas assez de place. Ce cas n'a pas été corrigé plus avant faute de temps ; une piste identifiée est d'appliquer le même critère de reconnaissance "ressemble à de la MRZ" dès cette première passe, pour garantir que le recadrage de secours ne coupe jamais cette zone.

## 5. Limites et pistes d'amélioration

- **4 échantillons réels testés** à ce jour (l'énoncé en recommande 5 à 10) : les résultats sont solides sur 3 cartes sur 4, mais restent partiels sur la carte la moins nette.
- **Sensibilité à la qualité de la photo source** : contrairement aux zones fixes (qui échouaient sur le cadrage), EasyOCR échoue désormais sur la netteté/résolution insuffisante — une limite différente, mais toujours présente. Une consigne de prise de vue (distance, éclairage) donnée à l'utilisateur en amont réduirait ce risque en usage réel.
- **Recadrage de secours et MRZ** : voir la limite détaillée ci-dessus (§4) — un cas résiduel où la MRZ peut être tronquée avant sa localisation dynamique.
- **Aucun entraînement de modèle custom dans ce projet** : EasyOCR et Tesseract sont utilisés en inférence uniquement (modèles pré-entraînés par leurs éditeurs respectifs). Entraîner un détecteur de mise en page personnalisé nécessiterait des dizaines/centaines d'images annotées, hors de portée avec 4 échantillons disponibles — limite de données, pas de temps de développement.
- **Cross-validation OCR/MRZ** actuellement limitée à 3 champs (numero_cni en préfixe, sexe, date_expiration) ; pourrait être étendue à la date de naissance et à la nationalité.

## 6. Répartition du travail

*(à compléter par l'équipe)*
