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
Prétraitement (OpenCV) : niveaux de gris + redimensionnement canonique
        │
        ▼
Découpage en zones fixes calibrées (un crop par champ)
        │
        ▼
OCR par zone (Tesseract, psm/whitelist adaptés au champ)          Zone MRZ (bande basse du verso)
        │                                                                    │
        ▼                                                                    ▼
Validation / nettoyage (regex : dates, sexe, numéro CNI)      Parsing TD1 (ICAO 9303) + checksums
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

Le code est organisé par responsabilité : `preprocessing/` (OpenCV), `ocr/` (Tesseract), `mrz/` (parsing TD1 + checksums), `structuring/` (validation et croisement), `db/` (SQLAlchemy), `api/` (FastAPI).

## 3. Choix techniques et justification

**Moteur OCR — Tesseract plutôt qu'EasyOCR/PaddleOCR.** Installation la plus simple sous Windows (`winget`), empreinte légère, suffisant sur des photos nettes et bien éclairées. Compromis assumé : EasyOCR (deep learning) serait probablement plus robuste sur des photos de moins bonne qualité, mais son installation (PyTorch) et son temps d'exécution sont plus lourds — non justifié vu le délai de 5 jours.

**Segmentation par zones fixes calibrées plutôt que détection de layout.** Chaque champ est découpé à des coordonnées relatives fixes (`config.py`), calibrées empiriquement sur l'échantillon réel disponible (analyse de densité de pixels d'encre, plus fiable qu'un calibrage à l'œil). Compromis assumé : cette approche suppose un cadrage photo similaire d'une carte à l'autre ; une vraie détection de layout (ex. segmentation de document) généraliserait mieux mais demande un temps de développement que le délai ne permettait pas.

**Prétraitement minimal (niveaux de gris seuls).** Testé empiriquement : le débruitage (filtre bilatéral) et l'amélioration de contraste (CLAHE) **dégradent** l'OCR sur des photos déjà nettes, car ils accentuent le filigrane de fond de la carte au lieu de l'atténuer. Décision prise sur mesure plutôt que par principe ("lisibilité avant micro-optimisation").

**Paramètres OCR par champ (psm/whitelist).** Chaque champ utilise un mode de segmentation Tesseract (psm) et une liste de caractères autorisés adaptés à sa nature : ligne unique (psm 7) pour la plupart des champs, bloc de texte (psm 6) pour l'adresse, caractère isolé (psm 13) pour le sexe, chiffres stricts pour les dates et numéros.

**Parseur MRZ maison (TD1, ICAO 9303).** Demandé explicitement par l'énoncé ("parsing dédié"). Implémente le découpage des 3 lignes de 30 caractères et les chiffres de contrôle (check digits, poids cycliques 7-3-1). Permet une **validation croisée** OCR/MRZ : en cas de désaccord entre la valeur imprimée et la MRZ, le système fait confiance à la MRZ uniquement si son check digit est valide, sinon conserve la valeur OCR et le signale (`warnings`) — plutôt que de trancher silencieusement.

**PostgreSQL natif + SQLAlchemy/psycopg2, FastAPI.** PostgreSQL était déjà installé sur la machine de développement (pas de Docker nécessaire). Le schéma reprend tel quel le DDL fourni par l'énoncé (`cni_recto`/`cni_verso`, clé étrangère par `numero_cni`). Persistance en upsert (`INSERT ... ON CONFLICT DO UPDATE`) pour permettre de rejouer l'extraction d'une même carte sans erreur de doublon.

## 4. Résultats

Mesurés sur l'unique échantillon réel disponible à ce jour (une CNI, recto+verso), via `scripts/run_batch_test.py` comparant l'extraction à une vérité terrain saisie manuellement.

**Taux de complétion : 100%** (tous les champs produisent une valeur). **Taux d'exactitude global : 73%** (16 champs corrects sur 22).

| Champ | Attendu | Extrait | Exact |
|---|---|---|---|
| numero_cni | 10119980302000037 | 10119980302000037 | ✅ |
| prenom | MAMADOU | MAMADOU | ✅ |
| nom | GUEYE | GUEYE | ✅ |
| sexe | M | M | ✅ |
| taille | 1.85 | 1.85 | ✅ |
| lieu_naissance | MBAO | MBAO | ✅ |
| date_delivrance | 2017-02-18 | 2017-02-18 | ✅ |
| date_expiration | 2027-02-17 | 2027-02-17 | ✅ |
| centre_enregistrement | COMMISSARIAT DU POINT E | COMMISSARIAT DUPOINTE | ❌ (espaces perdus) |
| adresse_domicile | KEUR MBAYE FALL | KEUR MBAYE FALL | ✅ |
| code_pays | SEN | SEN | ✅ |
| numero_electeur | 102529882 | 102529882 | ✅ |
| region | DAKAR | DAKAR | ✅ |
| departement | PIKINE | PIKINE | ✅ |
| arrondissement | THIAROYE | THIAROYE | ✅ |
| commune | MBAO | MBAO | ✅ |
| lieu_vote | ECOLE KEUR MBAYE FALL | ECOI F KFIIR MRAYE FAII | ❌ (police mal reconnue) |
| bureau | 16 | 2 | ❌ (confusion glyphe "1") |
| nin | 1 769 1998 00087 | 1769 1998 00087 | ❌ (espace manquant) |
| mrz_ligne1 | I<SEN101199803<...  | T<SFEN101199803<... | ❌ (caractère inséré) |
| mrz_ligne2 | 9803020M2702179SEN... | 9803020M2702179SEN... | ✅ |
| mrz_ligne3 | GUEYE<<MAMADOU<...  | GUEYE<<MAMADOUX<... | ❌ (caractère inséré) |

**Analyse des échecs.** Trois causes distinctes, aucune liée à une erreur de calibrage des zones (vérifié visuellement champ par champ) :
1. **Espaces perdus** (centre_enregistrement, nin) : Tesseract fusionne des mots proches — correctible par une normalisation plus agressive ou un espacement de police plus large.
2. **Confusion de glyphes sur police stylisée** (lieu_vote, bureau) : le "1" de "16" est lu "4", certains caractères de "ECOLE KEUR MBAYE FALL" sont mal reconnus (L↔I, B↔R) — limite du modèle Tesseract `fra` sur cette police condensée, testé sans succès avec le modèle `eng` et différents psm.
3. **Caractères insérés en MRZ** (lignes 1 et 3) : un caractère parasite s'insère dans le flux OCR, décalant l'alignement des positions attendu par le format TD1 — la validation croisée détecte correctement l'échec du checksum plutôt que d'accepter une valeur fausse silencieusement.

## 5. Limites et pistes d'amélioration

- **Un seul échantillon réel testé** à ce jour (l'énoncé en recommande 5 à 10) : le taux de 73% n'est donc représentatif que d'une carte, pas d'une population de cartes variées (angles de prise de vue, qualité photo différente).
- Les zones de crop fixes ne généraliseraient pas à un cadrage photo très différent ; une détection de layout (ex. segmentation par contours de labels) serait plus robuste mais dépasse le budget temps du projet.
- EasyOCR ou un modèle Tesseract fine-tuné sur la police spécifique de la CNI pourraient corriger les confusions de glyphes observées (piste non explorée faute de temps).
- Cross-validation actuellement limitée à 3 champs (numero_cni, sexe, date_expiration) ; pourrait être étendue à la date de naissance et à la nationalité.

## 6. Répartition du travail

*(à compléter par l'équipe)*
