"""Service FastAPI d'upload et d'extraction des données de la CNI sénégalaise."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from cni_ocr.config import CORS_ORIGIN_REGEX, CORS_ORIGINS, TESSERACT_CMD
from cni_ocr.db.repository import (
    count_recto,
    get_by_numero_cni,
    get_stats,
    get_verso_by_numero_cni,
    list_recto,
    update_recto_fields,
    update_verso_fields,
    upsert_recto,
    upsert_verso,
)
from cni_ocr.db.session import engine, get_session
from cni_ocr.pipeline import process_cni
from cni_ocr.schemas import (
    CniCreateIn,
    CniDetailOut,
    CniExtractionResponse,
    CniRectoOut,
    CniUpdateIn,
    CniVersoOut,
    HealthResponse,
    StatsResponse,
)

app = FastAPI(
    title="OCR CNI Sénégal",
    description="Extraction OCR + MRZ des champs de la CNI sénégalaise, persistance PostgreSQL.",
    version="0.1.0",
)

# Sans CORS, le navigateur bloque tout appel du frontend Vite (origine
# différente du backend). On autorise explicitement les origines de confiance
# configurées via CORS_ORIGINS. `expose_headers` rend X-Total-Count lisible
# côté frontend pour la pagination (cf. GET /cni).
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_origin_regex=CORS_ORIGIN_REGEX or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count"],
)

_ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png"}
_MAX_UPLOAD_SIZE = 10 * 1024 * 1024  # 10 Mo, largement suffisant pour une photo de carte


def _database_is_reachable() -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False


def _tesseract_is_available() -> bool:
    import os

    return os.path.isfile(TESSERACT_CMD) or shutil.which("tesseract") is not None


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Vérifie que la base PostgreSQL et le binaire Tesseract sont accessibles."""
    database_ok = _database_is_reachable()
    tesseract_ok = _tesseract_is_available()
    return HealthResponse(
        status="ok" if (database_ok and tesseract_ok) else "degraded",
        database=database_ok,
        tesseract=tesseract_ok,
    )


async def _save_upload_to_tempfile(upload: UploadFile, tmp_dir: Path) -> Path:
    """Valide (type MIME, taille) puis écrit un UploadFile sur disque.

    Le contenu est relu depuis une requête HTTP externe: on ne lui fait jamais
    confiance sans validation (type et taille) avant de le passer à OpenCV/Tesseract.
    """
    if upload.content_type not in _ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=415,
            detail=f"Type de fichier non supporté: {upload.content_type} (jpeg/png attendus)",
        )

    destination = tmp_dir / f"{upload.filename or 'upload'}"
    size = 0
    with destination.open("wb") as buffer:
        while chunk := await upload.read(1024 * 1024):
            size += len(chunk)
            if size > _MAX_UPLOAD_SIZE:
                raise HTTPException(status_code=413, detail="Fichier trop volumineux (max 10 Mo)")
            buffer.write(chunk)

    return destination


@app.post("/extract", response_model=CniExtractionResponse)
async def extract(recto: UploadFile, verso: UploadFile, persist: bool = True) -> CniExtractionResponse:
    """Extrait les champs recto/verso + MRZ à partir de deux images uploadées.

    Params: `recto`, `verso` (fichiers image jpeg/png) ; `persist` (défaut `true`)
    pour enregistrer le résultat en base (upsert par numero_cni).
    Retour: champs structurés + `warnings` (désaccords OCR/MRZ, MRZ invalide).
    Codes: 415 si type de fichier non supporté, 413 si fichier trop volumineux,
    422 si le numéro de CNI n'a pu être extrait par aucune des deux sources.
    """
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        recto_path = await _save_upload_to_tempfile(recto, tmp_dir)
        verso_path = await _save_upload_to_tempfile(verso, tmp_dir)

        result = process_cni(str(recto_path), str(verso_path))

    if not result["recto"].get("numero_cni"):
        raise HTTPException(
            status_code=422,
            detail="Numéro de CNI illisible (ni OCR ni MRZ) — impossible d'identifier la carte.",
        )

    persisted = False
    if persist:
        with get_session() as session:
            upsert_recto(session, result["recto"])
            upsert_verso(session, result["verso"])
        persisted = True

    return CniExtractionResponse(
        recto=CniRectoOut(**result["recto"]),
        verso=CniVersoOut(**result["verso"]),
        warnings=result["warnings"],
        persisted=persisted,
    )


@app.get("/stats", response_model=StatsResponse)
def stats() -> StatsResponse:
    """Statistiques pour le dashboard : total, créées aujourd'hui, par région."""
    with get_session() as session:
        return StatsResponse(**get_stats(session))


@app.get("/cni", response_model=list[CniRectoOut])
def list_cni(response: Response, offset: int = 0, limit: int = 20, search: str | None = None) -> list[CniRectoOut]:
    """Liste paginée des CNI déjà persistées.

    `search` (optionnel) filtre, insensible à la casse, sur numero_cni/nom/prenom.
    Le total (indépendant de la pagination) est renvoyé dans le header
    `X-Total-Count`, pour ne pas modifier le corps (tableau JSON) — exploitable
    par le frontend pour la pagination.
    """
    with get_session() as session:
        total = count_recto(session, search)
        response.headers["X-Total-Count"] = str(total)
        return [CniRectoOut.model_validate(r) for r in list_recto(session, offset, limit, search)]


@app.get("/cni/{numero_cni}", response_model=CniRectoOut)
def get_cni(numero_cni: str) -> CniRectoOut:
    """Relit les champs recto d'une CNI déjà persistée. 404 si absente."""
    with get_session() as session:
        recto = get_by_numero_cni(session, numero_cni)
        if recto is None:
            raise HTTPException(status_code=404, detail=f"Aucune CNI enregistrée pour {numero_cni!r}")
        return CniRectoOut.model_validate(recto)


@app.post("/cni", response_model=CniDetailOut)
def create_cni(payload: CniCreateIn) -> CniDetailOut:
    """Enregistre (upsert) une carte extraite après vérification manuelle.

    Utilisé quand l'extraction a été faite avec `persist=false` : le frontend
    envoie ici les champs recto+verso validés/corrigés pour les persister.
    Réenregistrer un `numero_cni` existant met la carte à jour (upsert).
    Mêmes validations métier qu'à l'extraction ; 422 si invalide.
    """
    numero = payload.recto.numero_cni
    with get_session() as session:
        upsert_recto(session, payload.recto.model_dump())
        upsert_verso(session, {**payload.verso.model_dump(), "numero_cni": numero})
        recto = get_by_numero_cni(session, numero)
        verso = get_verso_by_numero_cni(session, numero)
        return CniDetailOut(
            recto=CniRectoOut.model_validate(recto),
            verso=CniVersoOut.model_validate(verso) if verso is not None else CniVersoOut(),
        )


@app.get("/cni/{numero_cni}/detail", response_model=CniDetailOut)
def get_cni_detail(numero_cni: str) -> CniDetailOut:
    """Fiche complète (recto + verso) d'une CNI déjà persistée. 404 si absente."""
    with get_session() as session:
        recto = get_by_numero_cni(session, numero_cni)
        if recto is None:
            raise HTTPException(status_code=404, detail=f"Aucune CNI enregistrée pour {numero_cni!r}")
        verso = get_verso_by_numero_cni(session, numero_cni)
        return CniDetailOut(
            recto=CniRectoOut.model_validate(recto),
            # Verso théoriquement toujours présent (upsert conjoint à l'extraction) ;
            # on renvoie un verso vide plutôt que 500 si la ligne manque.
            verso=CniVersoOut.model_validate(verso) if verso is not None else CniVersoOut(),
        )


@app.patch("/cni/{numero_cni}", response_model=CniDetailOut)
def patch_cni(numero_cni: str, updates: CniUpdateIn) -> CniDetailOut:
    """Correction manuelle post-extraction des champs recto et/ou verso.

    Corps : champs partiels (validés comme à l'extraction : sexe M/F, dates ISO,
    taille plausible). Renvoie la fiche complète mise à jour.
    404 si la carte est inconnue, 422 si une validation échoue.
    """
    with get_session() as session:
        recto = get_by_numero_cni(session, numero_cni)
        if recto is None:
            raise HTTPException(status_code=404, detail=f"Aucune CNI enregistrée pour {numero_cni!r}")

        if updates.recto is not None:
            # exclude_unset : ne touche que les champs réellement transmis
            # (distingue "absent" de "envoyé à null" pour effacer un champ).
            update_recto_fields(session, numero_cni, updates.recto.model_dump(exclude_unset=True))
        if updates.verso is not None:
            update_verso_fields(session, numero_cni, updates.verso.model_dump(exclude_unset=True))

        recto = get_by_numero_cni(session, numero_cni)
        verso = get_verso_by_numero_cni(session, numero_cni)
        return CniDetailOut(
            recto=CniRectoOut.model_validate(recto),
            verso=CniVersoOut.model_validate(verso) if verso is not None else CniVersoOut(),
        )
