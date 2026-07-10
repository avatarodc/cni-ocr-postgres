# Contexte backend – API OCR CNI Sénégal

Ce document sert de référence technique pour l’équipe frontend qui consommera cette API. Le frontend intégré est une application **React 19 + Vite + TanStack Router/Query/Start** (dev server sur `http://localhost:5173`).

> Statut du backend au 9 juillet 2026 : API FastAPI fonctionnelle pour l’extraction OCR d’une CNI sénégalaise, avec persistance PostgreSQL, lecture de cartes déjà extraites, correction manuelle (PATCH), fiche détail recto+verso, statistiques dashboard et recherche. CORS activé pour le frontend Vite.

---

## 1. Vue d’ensemble

### 1.1 Stack exacte retenue

- Python : 3.11+ (indiqué dans [pyproject.toml](pyproject.toml))
- FastAPI : dépendance non figée dans [requirements.txt](requirements.txt) ; installation via `pip install -r requirements.txt`
- SQLAlchemy : version minimale 2.0 indiquée dans [requirements.txt](requirements.txt)
- Pydantic : version minimale 2 indiquée dans [requirements.txt](requirements.txt)
- Base de données : PostgreSQL
- Moteur OCR principal : Tesseract OCR pour la lecture de texte et la reconnaissance MRZ
- Moteur de détection de texte : EasyOCR pour la détection des boîtes de texte et l’appariement label → valeur
- Traitement image : OpenCV + Pillow + NumPy

### 1.2 Architecture du projet

Arborescence commentée des éléments clés :

- [api/main.py](api/main.py) : point d’entrée FastAPI. Définit les routes publiques et orchestre l’extraction.
- [src/cni_ocr/config.py](src/cni_ocr/config.py) : configuration centrale (chemins Tesseract, URL PostgreSQL, mots-clés de labels OCR).
- [src/cni_ocr/pipeline.py](src/cni_ocr/pipeline.py) : orchestration complète du pipeline : recto → verso → MRZ → validation croisée.
- [src/cni_ocr/schemas.py](src/cni_ocr/schemas.py) : schémas Pydantic exposés au client (request/response).
- [src/cni_ocr/ocr/](src/cni_ocr/ocr/) : logique OCR réelle.
  - [src/cni_ocr/ocr/recto.py](src/cni_ocr/ocr/recto.py) : extraction des champs recto.
  - [src/cni_ocr/ocr/verso.py](src/cni_ocr/ocr/verso.py) : extraction des champs verso et des 3 lignes MRZ.
  - [src/cni_ocr/ocr/engine.py](src/cni_ocr/ocr/engine.py) : wrapper Tesseract centralisé.
  - [src/cni_ocr/ocr/detection_engine.py](src/cni_ocr/ocr/detection_engine.py) : wrapper EasyOCR.
  - [src/cni_ocr/ocr/text_box.py](src/cni_ocr/ocr/text_box.py) : logique d’appariement label → valeur.
- [src/cni_ocr/preprocessing/](src/cni_ocr/preprocessing/) : prétraitement image (redressement, isolation, redimensionnement).
- [src/cni_ocr/structuring/](src/cni_ocr/structuring/) : nettoyage, validation et validation croisée OCR/MRZ.
- [src/cni_ocr/mrz/](src/cni_ocr/mrz/) : parsing MRZ au format TD1 et vérification des checksums.
- [src/cni_ocr/db/](src/cni_ocr/db/) : couche persistance SQLAlchemy.
  - [src/cni_ocr/db/models.py](src/cni_ocr/db/models.py) : modèles SQLAlchemy.
  - [src/cni_ocr/db/repository.py](src/cni_ocr/db/repository.py) : opérations de lecture/écriture/upsert.
  - [src/cni_ocr/db/session.py](src/cni_ocr/db/session.py) : session SQLAlchemy et factory.
- [db/ddl.sql](db/ddl.sql) : schéma PostgreSQL.
- [db/init_db.py](db/init_db.py) : initialisation de la base.
- [data/samples/](data/samples/) : exemples d’images et vérité terrain utilisée dans les tests.
- [tests/](tests/) : tests de validation du pipeline.

### 1.3 Lancer le serveur en local

#### Prérequis

- Python 3.11+
- PostgreSQL démarré localement
- Base de données `cni_db` créée
- Tesseract installé et accessible
- Dossier de données linguistiques Tesseract renseigné via `TESSDATA_PREFIX`

#### Variables d’environnement

Le projet attend :

- `DATABASE_URL` : URL SQLAlchemy PostgreSQL
- `TESSERACT_CMD` : chemin vers l’exécutable Tesseract
- `TESSDATA_PREFIX` : dossier contenant les fichiers `.traineddata`

Exemple via [/.env.example](.env.example) :

```env
DATABASE_URL=postgresql+psycopg2://postgres@127.0.0.1:5432/cni_db
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
TESSDATA_PREFIX=C:\path\to\cni-ocr-postgres\tessdata
```

#### Démarrage

```bash
python -m venv .venv
source .venv/bin/activate   # macOS/Linux
pip install -r requirements.txt
python db/init_db.py
uvicorn api.main:app --reload
```

> ⚠️ **Premier appel à `/extract`** : EasyOCR télécharge ses modèles (~100 Mo) depuis Internet. Sur macOS avec le Python de python.org, la vérification TLS échoue faute de bundle de certificats CA (`CERTIFICATE_VERIFY_FAILED`). Le backend contourne ce problème automatiquement en pointant `SSL_CERT_FILE` vers le bundle `certifi` (cf. [config.py](src/cni_ocr/config.py)). Une fois les modèles téléchargés (dans `~/.EasyOCR/model/`), les appels suivants sont hors-ligne.

Le serveur écoute par défaut sur :

- http://127.0.0.1:8000
- documentation Swagger : http://127.0.0.1:8000/docs
- documentation ReDoc : http://127.0.0.1:8000/redoc

#### Conteneurisation

Aucune configuration Dockerfile ou docker-compose n’est fournie dans le dépôt.

---

## 2. Endpoints de l’API

Tous les endpoints sont exposés sans préfixe global. Aucune route n’est sous `/api/v1`.

### 2.1 GET /health

Vérifie que la base PostgreSQL et le binaire Tesseract sont accessibles.

- Méthode : GET
- Chemin complet : `/health`
- Paramètres : aucun
- Corps : aucun
- Réponse succès : 200 OK

Exemple de réponse :

```json
{
  "status": "ok",
  "database": true,
  "tesseract": true
}
```

Autre état possible :

```json
{
  "status": "degraded",
  "database": true,
  "tesseract": false
}
```

Erreurs possibles :

- 500 interne si une exception non prévue survient lors de la vérification de la base/Tesseract (le code actuel retourne un objet normalisé et ne couvre pas explicitement ce cas de façon riche).

Traitement : synchrone, très rapide.

---

### 2.2 POST /extract

Extrait les données d’un recto et d’un verso de CNI, via OCR, puis optionnellement les persiste en base PostgreSQL.

- Méthode : POST
- Chemin complet : `/extract`
- Paramètres :
  - `persist` : booléen optionnel, query parameter, valeur par défaut `true`
- Corps de la requête : `multipart/form-data`
  - champ fichier `recto` : image JPEG ou PNG du recto de la CNI
  - champ fichier `verso` : image JPEG ou PNG du verso de la CNI

#### Format exact attendu

```http
Content-Type: multipart/form-data
```

Exemple de formulaire :

- `recto` = fichier image
- `verso` = fichier image
- `persist` = `true`

#### Réponse de succès

- Code : 200 OK
- Format : JSON

Exemple réaliste :

```json
{
  "recto": {
    "numero_cni": "10119980302000037",
    "prenom": "MAMADOU",
    "nom": "GUEYE",
    "sexe": "M",
    "taille": 1.85,
    "lieu_naissance": "MBAO",
    "date_delivrance": "2017-02-18",
    "date_expiration": "2027-02-17",
    "centre_enregistrement": "COMMISSARIAT DU POINT E",
    "adresse_domicile": "KEUR MBAYE FALL"
  },
  "verso": {
    "code_pays": "SEN",
    "numero_electeur": "102529882",
    "region": "DAKAR",
    "departement": "PIKINE",
    "arrondissement": "THIAROYE",
    "commune": "MBAO",
    "lieu_vote": "ECOLE KEUR MBAYE FALL",
    "bureau": "16",
    "nin": "1 769 1998 00087",
    "mrz_ligne1": "I<SEN101199803<020000378<<<<<<",
    "mrz_ligne2": "9803020M2702179SEN<<<<<<<<<<<2",
    "mrz_ligne3": "GUEYE<<MAMADOU<<<<<<<<<<<<<<<<<"
  },
  "warnings": [],
  "persisted": true
}
```

#### Réponses d’erreur

- 415 Unsupported Media Type : type MIME non supporté

```json
{
  "detail": "Type de fichier non supporté: application/pdf (jpeg/png attendus)"
}
```

- 413 Payload Too Large : un fichier dépasse 10 Mo

```json
{
  "detail": "Fichier trop volumineux (max 10 Mo)"
}
```

- 422 Unprocessable Entity : le numéro de CNI n’a pas pu être extrait, ni par OCR ni par MRZ

```json
{
  "detail": "Numéro de CNI illisible (ni OCR ni MRZ) — impossible d'identifier la carte."
}
```

#### Traitement synchrone ou asynchrone

Le traitement est entièrement synchrone. L’appel bloque jusqu’à l’obtention du résultat OCR et de la réponse HTTP. Il n’existe ni job, ni polling, ni file d’attente, ni endpoint de suivi d’état.

---

### 2.3 GET /cni/{numero_cni}

Lit les champs recto d’une carte déjà persistée et les renvoie au client.

- Méthode : GET
- Chemin complet : `/cni/{numero_cni}`
- Paramètres :
  - `numero_cni` (path parameter, obligatoire)
- Corps : aucun

#### Réponse de succès

- Code : 200 OK

Exemple :

```json
{
  "numero_cni": "10119980302000037",
  "prenom": "MAMADOU",
  "nom": "GUEYE",
  "sexe": "M",
  "taille": 1.85,
  "lieu_naissance": "MBAO",
  "date_delivrance": "2017-02-18",
  "date_expiration": "2027-02-17",
  "centre_enregistrement": "COMMISSARIAT DU POINT E",
  "adresse_domicile": "KEUR MBAYE FALL"
}
```

#### Réponses d’erreur

- 404 Not Found : aucune carte n’est enregistrée pour ce numéro

```json
{
  "detail": "Aucune CNI enregistrée pour '10119980302000037'"
}
```

#### Traitement

Synchrone, très rapide (lecture DB).

---

### 2.4 GET /cni

Liste les cartes déjà persistées, avec pagination simple.

- Méthode : GET
- Chemin complet : `/cni`
- Paramètres de requête :
  - `offset` : entier, défaut `0`
  - `limit` : entier, défaut `20`
  - `search` : chaîne optionnelle. Filtre insensible à la casse (ILIKE) sur `numero_cni`, `nom` et `prenom`.
- Corps : aucun

#### Réponse de succès

- Code : 200 OK
- Format : tableau JSON d’objets `CniRectoOut` (inchangé, rétrocompatible)
- Header : `X-Total-Count` = nombre total de cartes correspondant au filtre (indépendant de `offset`/`limit`), exploitable pour la pagination frontend.

Exemple : `GET /cni?search=diop&offset=0&limit=20` renvoie les cartes dont le nom/prénom/numéro contient « diop », avec `X-Total-Count: 3` si 3 cartes correspondent.

Exemple :

```json
[
  {
    "numero_cni": "10119980302000037",
    "prenom": "MAMADOU",
    "nom": "GUEYE",
    "sexe": "M",
    "taille": 1.85,
    "lieu_naissance": "MBAO",
    "date_delivrance": "2017-02-18",
    "date_expiration": "2027-02-17",
    "centre_enregistrement": "COMMISSARIAT DU POINT E",
    "adresse_domicile": "KEUR MBAYE FALL"
  },
  {
    "numero_cni": "10119990820000323",
    "prenom": "PAPA BADARA",
    "nom": "NDIAYE",
    "sexe": "M",
    "taille": 1.87,
    "lieu_naissance": "DAKAR",
    "date_delivrance": "2018-11-30",
    "date_expiration": "2028-11-29",
    "centre_enregistrement": "P. DE POLICE GRAND YOFF",
    "adresse_domicile": "ZONE DE CAPTAGE PLLE 106 FT3"
  }
]
```

#### Réponses d’erreur

- 422 Unprocessable Entity : si `offset` ou `limit` ne sont pas des entiers valides

#### Traitement

Synchrone, lecture DB.

---

### 2.4bis POST /cni

Enregistre (upsert) une carte **après vérification manuelle**. Sert au flux où l'extraction est faite avec `persist=false` : le frontend affiche l'écran de vérification, puis envoie ici les champs recto+verso validés/corrigés pour les persister.

- Méthode : POST
- Chemin complet : `/cni`
- Corps : `application/json`, schéma `CniCreateIn` (`recto` avec `numero_cni` **requis**, `verso` optionnel — tous deux acceptant les mêmes champs que l'extraction, MRZ incluse).

Mêmes validations métier que l'extraction (`numero_cni` numérique 10-20, `sexe` ∈ {M,F}, `taille` plausible, dates ISO). Réenregistrer un `numero_cni` existant **met à jour** la carte (upsert, pas de doublon).

#### Exemple de requête

```json
{
  "recto": { "numero_cni": "10119980302000037", "prenom": "MAMADOU", "nom": "GUEYE", "sexe": "M" },
  "verso": { "code_pays": "SEN", "region": "DAKAR", "mrz_ligne1": "I<SEN101199803<020000378<<<<<<" }
}
```

#### Réponses

- 200 OK : fiche complète enregistrée (même format que `GET /cni/{numero_cni}/detail`).
- 422 : validation échouée (ex. `numero_cni` non numérique, `sexe` hors {M,F}).

---

### 2.5 GET /cni/{numero_cni}/detail

Renvoie la fiche **complète** d’une carte persistée : recto + verso (contrairement à `GET /cni/{numero_cni}` qui ne renvoie que le recto, toujours disponible).

- Méthode : GET
- Chemin complet : `/cni/{numero_cni}/detail`
- Paramètres : `numero_cni` (path)

#### Réponse de succès — 200 OK

```json
{
  "recto": {
    "numero_cni": "10119980302000037",
    "prenom": "MAMADOU",
    "nom": "GUEYE",
    "sexe": "M",
    "taille": 1.85,
    "lieu_naissance": "MBAO",
    "date_delivrance": "2017-02-18",
    "date_expiration": "2027-02-17",
    "centre_enregistrement": "COMMISSARIAT DU POINT E",
    "adresse_domicile": "KEUR MBAYE FALL"
  },
  "verso": {
    "code_pays": "SEN",
    "numero_electeur": "102529882",
    "region": "DAKAR",
    "departement": "PIKINE",
    "arrondissement": "THIAROYE",
    "commune": "MBAO",
    "lieu_vote": "ECOLE KEUR MBAYE FALL",
    "bureau": "16",
    "nin": "1 769 1998 00087",
    "mrz_ligne1": "I<SEN101199803<020000378<<<<<<",
    "mrz_ligne2": "9803020M2702179SEN<<<<<<<<<<<2",
    "mrz_ligne3": "GUEYE<<MAMADOU<<<<<<<<<<<<<<<<<"
  }
}
```

#### Erreur

- 404 Not Found : `{ "detail": "Aucune CNI enregistrée pour '10119980302000037'" }`

---

### 2.6 PATCH /cni/{numero_cni}

Correction manuelle post-extraction des champs recto et/ou verso (écran de vérification). Mise à jour **partielle** : seuls les champs transmis sont modifiés.

- Méthode : PATCH
- Chemin complet : `/cni/{numero_cni}`
- Paramètres : `numero_cni` (path)
- Corps : `application/json`, schéma `CniUpdateIn` (sous-objets `recto` et/ou `verso`, tous champs optionnels).

`numero_cni` **n’est pas modifiable** : il identifie la carte (clé d’upsert + clé étrangère du verso) et reste porté par l’URL. Tout champ inconnu (dont `numero_cni` dans le corps) provoque un 422 (`extra="forbid"`).

Validations métier (identiques à l’extraction) : `sexe` ∈ {`M`,`F`}, `taille` dans une plage plausible (0.5–2.5 m), dates au format ISO `YYYY-MM-DD`. Envoyer un champ à `null` l’efface ; ne pas envoyer un champ le laisse inchangé.

#### Exemple de requête

```json
{
  "recto": { "prenom": "MAMADOU", "sexe": "M", "taille": 1.85 },
  "verso": { "commune": "MBAO" }
}
```

#### Réponse de succès — 200 OK

Renvoie la fiche complète mise à jour, **même format que `GET /cni/{numero_cni}/detail`** (`{ "recto": ..., "verso": ... }`).

#### Erreurs

- 404 Not Found : carte inconnue — `{ "detail": "Aucune CNI enregistrée pour '...'" }`
- 422 Unprocessable Entity : validation échouée (ex. `sexe` hors {M,F}, date non ISO, taille hors plage, champ inconnu).

---

### 2.7 GET /stats

Statistiques pour le dashboard.

- Méthode : GET
- Chemin complet : `/stats`
- Paramètres : aucun

#### Réponse de succès — 200 OK

```json
{
  "total_cartes": 42,
  "cartes_aujourd_hui": 3,
  "repartition_par_region": [
    { "region": "DAKAR", "count": 25 },
    { "region": "THIES", "count": 10 }
  ]
}
```

- `cartes_aujourd_hui` : cartes dont `created_at::date` = date du jour (nécessite la colonne `created_at`, cf. migration `db/migrations/001_add_created_at.sql`).
- `repartition_par_region` : regroupement par `cni_verso.region` (régions nulles exclues), triées par effectif décroissant.

---

## 3. Schémas de données

### 3.1 Schémas Pydantic exposés

#### CniRectoOut

Champ | Type | Obligatoire | Notes
---|---|---:|---
`numero_cni` | `str` | oui | identifiant de la carte, utilisé comme clé d’upsert
`prenom` | `str \| None` | non | prénom extrait côté recto
`nom` | `str \| None` | non | nom de famille
`sexe` | `str \| None` | non | valeur attendue `M` ou `F`
`taille` | `float \| None` | non | valeur en mètres, ex. `1.85`
`lieu_naissance` | `str \| None` | non | libre
`date_delivrance` | `date \| None` | non | sérialisé en `YYYY-MM-DD`
`date_expiration` | `date \| None` | non | sérialisé en `YYYY-MM-DD`
`centre_enregistrement` | `str \| None` | non | libre
`adresse_domicile` | `str \| None` | non | libre

#### CniVersoOut

Champ | Type | Obligatoire | Notes
---|---|---:|---
`code_pays` | `str \| None` | non | ex. `SEN`
`numero_electeur` | `str \| None` | non | libre
`region` | `str \| None` | non | libre
`departement` | `str \| None` | non | libre
`arrondissement` | `str \| None` | non | libre
`commune` | `str \| None` | non | libre
`lieu_vote` | `str \| None` | non | libre
`bureau` | `str \| None` | non | libre
`nin` | `str \| None` | non | numéro d’identification national
`mrz_ligne1` | `str \| None` | non | ligne MRZ brute OCR
`mrz_ligne2` | `str \| None` | non | ligne MRZ brute OCR
`mrz_ligne3` | `str \| None` | non | ligne MRZ brute OCR

#### CniExtractionResponse

Champ | Type | Obligatoire | Notes
---|---|---:|---
`recto` | `CniRectoOut` | oui | champs extraits du recto
`verso` | `CniVersoOut` | oui | champs extraits du verso
`warnings` | `list[str]` | non | avertissements OCR/MRZ
`persisted` | `bool` | oui | indique si l’upsert a été effectué

#### HealthResponse

Champ | Type | Obligatoire | Notes
---|---|---:|---
`status` | `str` | oui | `ok` ou `degraded`
`database` | `bool` | oui | accès DB
`tesseract` | `bool` | oui | accès binaire Tesseract

#### CniDetailOut

Renvoyé par `GET /cni/{numero_cni}/detail` et `PATCH /cni/{numero_cni}`.

Champ | Type | Obligatoire | Notes
---|---|---:|---
`recto` | `CniRectoOut` | oui | champs recto persistés
`verso` | `CniVersoOut` | oui | champs verso persistés (objet à champs `null` si aucun verso)

#### CniUpdateIn

Corps du `PATCH /cni/{numero_cni}`. `extra="forbid"` : tout champ inconnu → 422.

Champ | Type | Obligatoire | Notes
---|---|---:|---
`recto` | `CniRectoUpdate \| None` | non | sous-objet, tous champs optionnels
`verso` | `CniVersoUpdate \| None` | non | sous-objet, tous champs optionnels

`CniRectoUpdate` reprend les champs de `CniRectoOut` **sauf `numero_cni`** (non modifiable), avec validations : `sexe` ∈ {M,F} (normalisé en majuscule), `taille` ∈ [0.5, 2.5], dates ISO. `CniVersoUpdate` reprend les champs de `CniVersoOut` (texte libre).

#### StatsResponse

Renvoyé par `GET /stats`.

Champ | Type | Obligatoire | Notes
---|---|---:|---
`total_cartes` | `int` | oui | nombre total de cartes (recto)
`cartes_aujourd_hui` | `int` | oui | cartes créées aujourd’hui (`created_at::date`)
`repartition_par_region` | `list[{region: str, count: int}]` | oui | regroupement par région verso, tri décroissant

### 3.2 Validation métier réelle

Les schémas Pydantic ne contiennent pas toutes les contraintes métier. Les règles réelles sont appliquées dans [src/cni_ocr/structuring/validators.py](src/cni_ocr/structuring/validators.py) :

- `numero_cni` : uniquement des chiffres, nettoyé à partir de l’OCR, accepté si longueur 10 à 20 chiffres
- `sexe` : seulement `M` ou `F`, sinon `None`
- `date_delivrance` / `date_expiration` : parse à partir de formats FR `DD/MM/YYYY` ou variantes OCR, puis conversion en `date`
- `taille` : parse de valeurs en centimètres (`185cm`) ou mètres avec virgule (`1,85`) en float

### 3.3 Mapping avec PostgreSQL

Le backend s’appuie sur deux tables :

- [db/ddl.sql](db/ddl.sql) → `cni_recto`
- [db/ddl.sql](db/ddl.sql) → `cni_verso`

Mapping détaillé :

- `CniRectoOut` ↔ `cni_recto`
  - `numero_cni` → `cni_recto.numero_cni`
  - `prenom` → `cni_recto.prenom`
  - `nom` → `cni_recto.nom`
  - `sexe` → `cni_recto.sexe`
  - `taille` → `cni_recto.taille`
  - `lieu_naissance` → `cni_recto.lieu_naissance`
  - `date_delivrance` → `cni_recto.date_delivrance`
  - `date_expiration` → `cni_recto.date_expiration`
  - `centre_enregistrement` → `cni_recto.centre_enregistrement`
  - `adresse_domicile` → `cni_recto.adresse_domicile`

- `CniVersoOut` ↔ `cni_verso`
  - `code_pays` → `cni_verso.code_pays`
  - `numero_electeur` → `cni_verso.numero_electeur`
  - `region` → `cni_verso.region`
  - `departement` → `cni_verso.departement`
  - `arrondissement` → `cni_verso.arrondissement`
  - `commune` → `cni_verso.commune`
  - `lieu_vote` → `cni_verso.lieu_vote`
  - `bureau` → `cni_verso.bureau`
  - `nin` → `cni_verso.nin`
  - `mrz_ligne1/2/3` → colonnes correspondantes
  - `numero_cni` est aussi enregistré pour lier verso et recto

Les deux tables possèdent une colonne `created_at TIMESTAMP DEFAULT now()` (non exposée dans les schémas de sortie, utilisée par `GET /stats`). Sur une base préexistante, l’appliquer via `db/migrations/001_add_created_at.sql` (idempotent).

### 3.4 Format des dates renvoyées

Les dates sont renvoyées au format ISO 8601 date, donc sous la forme :

```json
"date_expiration": "2027-02-17"
```

Ce n’est pas un format `DD/MM/YYYY` côté API ; c’est un `YYYY-MM-DD` standard JSON/Pydantic.

---

## 4. Authentification & sécurité

### 4.1 Authentification

Il n’existe actuellement aucune authentification sur l’API.

- Pas de JWT
- Pas de clé API
- Pas de session
- Pas de login endpoint
- Pas de middleware d’authentification

En pratique, toute personne qui connaît l’URL de l’API peut appeler les routes.

### 4.2 CORS

✅ CORS est désormais activé (`CORSMiddleware` dans [api/main.py](api/main.py)).

Les origines autorisées sont configurables via deux variables d’environnement :

- `CORS_ORIGINS` : liste blanche explicite (séparée par des virgules). Le dev server du frontend écoute sur **8080** (imposé par `@lovable.dev/vite-tanstack-config`, avec repli 8081… si le port est occupé) ; 5173 reste listé par tolérance.
- `CORS_ORIGIN_REGEX` : regex autorisant tout `localhost`/`127.0.0.1` quel que soit le port (défaut `https?://(localhost|127\.0\.0\.1):\d+`), pour absorber le port variable du dev server.

```
CORS_ORIGINS=http://localhost:8080,http://127.0.0.1:8080,http://localhost:5173,http://127.0.0.1:5173
CORS_ORIGIN_REGEX=https?://(localhost|127\.0\.0\.1):\d+
```

Le header `X-Total-Count` (pagination `GET /cni`) est exposé via `expose_headers`. **En production**, vider `CORS_ORIGIN_REGEX` et restreindre `CORS_ORIGINS` aux domaines HTTPS de confiance.

### 4.3 Sécurité générale

- Les images uploadées sont validées en type MIME et taille avant traitement.
- Les fichiers sont écrits dans un répertoire temporaire local, puis supprimés après traitement.
- Les données sont persistées via SQLAlchemy et un upsert par `numero_cni`.
- Les champs sensibles (NIN, numéro de carte, etc.) sont retournés en clair par l’API ; il n’y a pas de masquage ou de chiffrement côté API.

---

## 5. Contraintes techniques pour le frontend

### 5.1 Taille et formats uploadés

- Taille maximale par fichier : 10 Mo
- Formats acceptés : `image/jpeg`, `image/png`
- Les deux fichiers sont obligatoires sur `POST /extract`

### 5.2 Temps de traitement moyen

Le backend ne fournit pas de benchmark officiel. Le traitement inclut :

- chargement et prétraitement image
- détection OCR (EasyOCR)
- OCR Tesseract pour la MRZ
- validation et structuration

Estimation réaliste pour un environnement local standard :

- 5 à 15 secondes par extraction sur machine correcte
- jusqu’à 20 à 40 secondes sur machine plus lente ou image de moindre qualité

Le frontend doit donc prévoir un loader long, un état “traitement en cours”, et la possibilité de timeout utilisateur si nécessaire.

### 5.3 Pagination

La liste des cartes est paginée via :

- `offset` : entier, défaut `0`
- `limit` : entier, défaut `20`

Exemple :

```http
GET /cni?offset=0&limit=20
```

Pas de pagination par `page/size`, ni de métadonnées de pagination (`total`, `pages`, `next`) dans la réponse actuelle.

### 5.4 Filtres et recherche disponibles

Aucun filtre ni recherche n’existe aujourd’hui sur la liste.

- Pas de recherche textuelle sur prénom/nom/numéro de carte
- Pas de filtre par date
- Pas de filtre par région ou département
- Pas de tri configurable

---

## 6. Points d’attention / manques pour les écrans frontend

Le backend couvre partiellement les cas d’usage frontend attendus, mais plusieurs manques sont visibles.

### 6.1 Écran 1 – Upload recto/verso

✅ Couvert :

- `POST /extract` accepte deux fichiers images
- le flux est fonctionnel

⚠️ Manques potentiels :

- pas de prévisualisation côté backend
- pas de progression intermédiaire
- pas de support de format autre que JPEG/PNG

### 6.2 Écran 2 – Suivi du traitement

❌ Non couvert par le backend actuel :

- aucun endpoint de suivi de job
- aucun état `pending`, `processing`, `done`, `failed`
- aucun polling possible
- l’API est bloquante, elle renvoie uniquement un résultat final

### 6.3 Écran 3 – Vérification/correction des champs extraits avec mise à jour

✅ Couvert désormais :

- `PATCH /cni/{numero_cni}` corrige les champs recto et/ou verso (mise à jour partielle)
- mêmes validations métier qu’à l’extraction (422 si invalide)

⚠️ Note : les `warnings` d’extraction ne sont pas persistés en base ; le frontend les tient de la réponse `POST /extract` (le PATCH ne les renvoie pas).

### 6.4 Écran 4 – Dashboard liste + KPIs + filtres

✅ Couvert désormais :

- `GET /cni` liste les cartes, avec `search` (numero/nom/prenom) et header `X-Total-Count` pour la pagination
- `GET /stats` fournit les KPIs (total, cartes du jour, répartition par région)

⚠️ Restent hors périmètre : filtres par date/département, tri configurable avancé.

### 6.5 Écran 5 – Vue détail + export

✅ Couvert désormais :

- `GET /cni/{numero_cni}/detail` regroupe recto + verso + MRZ

⚠️ Restent hors périmètre : export CSV/PDF côté serveur, téléchargement de l’image originale (l’export reste côté client pour l’instant).

### 6.6 Écran 6 – Login

❌ Non couvert :

- aucun endpoint de login
- aucune authentification
- aucune gestion de rôle ou de permission

---

## 7. Points utiles pour le frontend

- Le frontend doit traiter `POST /extract` comme une opération bloquante et longue.
- Il doit prévoir une gestion explicite des erreurs `415`, `413`, `422`.
- Pour les détails d’une carte, il faut attendre une évolution du backend si l’interface doit afficher à la fois le recto, le verso, la MRZ et les warnings.
- Pour un tableau de bord, il faudra probablement ajouter un endpoint dédié de statistiques et une API de filtrage.
- Pour une vraie expérience de type SaaS, l’ajout de CORS et d’une authentification est fortement recommandé.

---

## 8. Résumé opérationnel pour le frontend

En pratique, le frontend peut déjà :

1. uploader deux images via `POST /extract`
2. attendre la réponse JSON complète
3. afficher les champs extraits immédiatement
4. lire une carte existante via `GET /cni/{numero_cni}`
5. lister des cartes via `GET /cni?offset=0&limit=20`

Mais il ne peut pas encore, sans évolution backend :

- suivre un traitement asynchrone
- corriger un enregistrement après extraction
- afficher des KPIs métier
- filtrer ou rechercher efficacement les cartes
- se connecter de façon sécurisée
