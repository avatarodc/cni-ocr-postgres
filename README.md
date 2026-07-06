# OCR CNI Sénégal → PostgreSQL

Extraction automatique des champs recto/verso et de la zone MRZ d'une CNI sénégalaise (OCR Tesseract + parsing ICAO 9303 TD1), structuration/validation des données, et persistance dans PostgreSQL via une API FastAPI.

Projet tutoré ISI — module Intelligence Artificielle.

## Installation

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env   # puis renseigner le mot de passe PostgreSQL
```

Tesseract-OCR doit être installé séparément :

```powershell
winget install --id tesseract-ocr.tesseract -e
```

Le package winget n'installe pas `fra.traineddata` (données linguistiques françaises) et son dossier `tessdata` sous `C:\Program Files\` n'est pas modifiable sans droits admin. Solution retenue : télécharger les fichiers `.traineddata` dans un dossier `tessdata/` local au projet (ignoré par git) et pointer `TESSDATA_PREFIX` dessus :

```powershell
New-Item -ItemType Directory -Force -Path tessdata | Out-Null
Invoke-WebRequest -Uri "https://github.com/tesseract-ocr/tessdata/raw/main/fra.traineddata" -OutFile "tessdata\fra.traineddata"
Invoke-WebRequest -Uri "https://github.com/tesseract-ocr/tessdata/raw/main/eng.traineddata" -OutFile "tessdata\eng.traineddata"
Copy-Item "C:\Program Files\Tesseract-OCR\tessdata\osd.traineddata" "tessdata\osd.traineddata"
```

Puis renseigner dans `.env` : `TESSERACT_CMD` (chemin de l'exécutable) et `TESSDATA_PREFIX` (ce dossier local).

## Base de données

```powershell
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE DATABASE cni_db;"
python db\init_db.py
```

## Lancer l'API

```powershell
uvicorn api.main:app --reload
```

Documentation interactive : http://127.0.0.1:8000/docs

## Démo (soutenance)

Séquence recommandée, à répéter une fois avant la présentation :

1. Vérifier que PostgreSQL tourne : `Get-Service postgresql-x64-16` (statut `Running`).
2. Activer le venv puis lancer l'API : `uvicorn api.main:app --reload`.
3. Ouvrir http://127.0.0.1:8000/docs (Swagger UI).
4. `GET /health` → montre que DB + Tesseract sont bien accessibles (`{"status":"ok",...}`).
5. `POST /extract` → `Try it out`, uploader une image dans `recto` et une dans `verso` (`data/samples/recto/*.jpeg` et `verso/*.jpeg`), `persist=true`, `Execute`. La réponse JSON montre les champs extraits + `warnings` (désaccords OCR/MRZ éventuels).
6. `GET /cni/{numero_cni}` avec le numéro renvoyé à l'étape 5 → montre que la donnée est bien relue depuis PostgreSQL (persistance réelle, pas un mock).
7. (Optionnel, pour montrer la base directement) :
   ```powershell
   & "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -d cni_db -c "SELECT numero_cni, prenom, nom FROM cni_recto;"
   ```

En cas de souci réseau/matériel le jour J, garder une capture d'écran ou un enregistrement de cette séquence en secours.

## Tests

```powershell
pytest tests/
python scripts\run_batch_test.py
```

## Structure du projet

- `src/cni_ocr/preprocessing/` — redressement, recadrage, débruitage (OpenCV)
- `src/cni_ocr/ocr/` — extraction des champs recto/verso et de la bande MRZ (Tesseract)
- `src/cni_ocr/mrz/` — parsing MRZ TD1 (ICAO 9303) et calcul des checksums
- `src/cni_ocr/structuring/` — validation/nettoyage des champs et croisement OCR/MRZ
- `src/cni_ocr/db/` — modèles SQLAlchemy et accès aux données
- `api/` — service FastAPI (upload + extraction)
- `db/ddl.sql` — script de création des tables PostgreSQL
- `data/samples/` — images de test et vérité terrain (`ground_truth.csv`)
- `scripts/run_batch_test.py` — mesure du taux de réussite d'extraction
- `report/` — rapport final du projet
