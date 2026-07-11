"""Service FastAPI d'upload et d'extraction des données de la CNI sénégalaise."""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from cni_ocr.config import TESSERACT_CMD
from cni_ocr.db.repository import (
    count_recto,
    get_by_numero_cni,
    get_stats,
    list_recto,
    update_recto_partial,
    update_verso_partial,
    upsert_recto,
    upsert_verso,
)
from cni_ocr.db.session import engine, get_session
from cni_ocr.pipeline import process_cni
from cni_ocr.schemas import (
    CniCreateIn,
    CniDetail,
    CniExtractionResponse,
    CniRectoOut,
    CniUpdateIn,
    CniVersoOut,
    HealthResponse,
    Stats,
)

app = FastAPI(
    title="OCR CNI Sénégal",
    description="Extraction OCR + MRZ des champs de la CNI sénégalaise, persistance PostgreSQL.",
    version="0.1.0",
)

# CORS : nécessaire pour que le frontend (servi sur une autre origine, ex.
# http://localhost:8080) puisse appeler cette API depuis le navigateur — sans
# ça, chaque requête fetch échoue silencieusement côté client avec une erreur
# réseau opaque, même si l'endpoint existe et fonctionne. `CORS_ORIGINS` liste
# des origines exactes (séparées par des virgules) ; `CORS_ORIGIN_REGEX`
# couvre par défaut tout localhost/127.0.0.1 quel que soit le port, pratique
# en développement où le port Vite peut changer (repli 8081, 8082...).
_cors_origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
_cors_origin_regex = os.environ.get("CORS_ORIGIN_REGEX", r"http://(localhost|127\.0\.0\.1)(:\d+)?")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_origin_regex=_cors_origin_regex,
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
    except (SQLAlchemyError, UnicodeDecodeError):
        # UnicodeDecodeError: psycopg2 échoue à décoder en UTF-8 un message
        # d'erreur serveur localisé (accents) quand l'authentification est
        # refusée — ce n'est pas une SQLAlchemyError, donc sans ce cas
        # explicite /health plantait (500) au lieu de renvoyer "degraded".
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


async def _save_upload_to_tempfile(upload: UploadFile, tmp_dir: Path, base_name: str) -> Path:
    """Valide (type MIME, taille) puis écrit un UploadFile sur disque.

    Le contenu est relu depuis une requête HTTP externe: on ne lui fait jamais
    confiance sans validation (type et taille) avant de le passer à OpenCV/Tesseract.

    Le nom de destination est entièrement recalculé (`base_name` fixe + extension
    validée) plutôt que de réutiliser `upload.filename` tel quel : un nom de
    fichier fourni par le client est une donnée externe non fiable, qui pourrait
    contenir une séquence de traversée de chemin (`../..`) ou des caractères
    posant problème plus loin dans le pipeline (accents non gérés par certaines
    API de fichier sous Windows) — n'en garder que l'extension, elle-même
    contrôlée, élimine les deux risques.
    """
    if upload.content_type not in _ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=415,
            detail=f"Type de fichier non supporté: {upload.content_type} (jpeg/png attendus)",
        )

    suffix = Path(upload.filename or "").suffix.lower()
    if suffix not in (".jpg", ".jpeg", ".png"):
        suffix = ".jpg" if upload.content_type == "image/jpeg" else ".png"
    destination = tmp_dir / f"{base_name}{suffix}"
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
        recto_path = await _save_upload_to_tempfile(recto, tmp_dir, "recto")
        verso_path = await _save_upload_to_tempfile(verso, tmp_dir, "verso")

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


@app.get("/cni/{numero_cni}", response_model=CniRectoOut)
def get_cni(numero_cni: str) -> CniRectoOut:
    """Relit les champs recto d'une CNI déjà persistée. 404 si absente."""
    with get_session() as session:
        recto = get_by_numero_cni(session, numero_cni)
        if recto is None:
            raise HTTPException(status_code=404, detail=f"Aucune CNI enregistrée pour {numero_cni!r}")
        return CniRectoOut.model_validate(recto)


@app.get("/cni/{numero_cni}/detail", response_model=CniDetail)
def get_cni_detail(numero_cni: str) -> CniDetail:
    """Fiche complète (recto + verso) d'une CNI déjà persistée. 404 si absente."""
    with get_session() as session:
        recto = get_by_numero_cni(session, numero_cni)
        if recto is None:
            raise HTTPException(status_code=404, detail=f"Aucune CNI enregistrée pour {numero_cni!r}")
        verso = recto.verso
        return CniDetail(
            recto=CniRectoOut.model_validate(recto),
            verso=CniVersoOut.model_validate(verso) if verso is not None else CniVersoOut(),
        )


@app.get("/cni", response_model=list[CniRectoOut])
def list_cni(response: Response, offset: int = 0, limit: int = 20, search: str | None = None) -> list[CniRectoOut]:
    """Liste paginée des CNI déjà persistées, filtrable par `search` (numéro,
    prénom ou nom). Le total (avant pagination) est renvoyé dans l'en-tête
    `X-Total-Count`, utilisé par le frontend pour la pagination."""
    with get_session() as session:
        response.headers["X-Total-Count"] = str(count_recto(session, search))
        return [CniRectoOut.model_validate(r) for r in list_recto(session, offset, limit, search)]


@app.post("/cni", response_model=CniDetail, status_code=201)
def create_cni(payload: CniCreateIn) -> CniDetail:
    """Enregistre (upsert) une CNI après vérification manuelle côté frontend —
    typiquement un `POST /extract` avec `persist=false` suivi d'une correction
    utilisateur, puis de cet appel pour persister la version validée."""
    recto_data = payload.recto.model_dump()
    with get_session() as session:
        recto = upsert_recto(session, recto_data)
        verso = None
        if payload.verso is not None:
            verso_data = payload.verso.model_dump()
            verso_data["numero_cni"] = recto_data["numero_cni"]
            verso = upsert_verso(session, verso_data)
        return CniDetail(
            recto=CniRectoOut.model_validate(recto),
            verso=CniVersoOut.model_validate(verso) if verso is not None else CniVersoOut(),
        )


@app.patch("/cni/{numero_cni}", response_model=CniDetail)
def patch_cni(numero_cni: str, payload: CniUpdateIn) -> CniDetail:
    """Correction partielle d'une CNI déjà persistée : un champ omis reste
    inchangé, un champ à `null` explicite l'efface (`exclude_unset`, cf.
    schemas.CniUpdateIn). 404 si la carte n'existe pas."""
    with get_session() as session:
        recto = get_by_numero_cni(session, numero_cni)
        if recto is None:
            raise HTTPException(status_code=404, detail=f"Aucune CNI enregistrée pour {numero_cni!r}")

        if payload.recto is not None:
            update_recto_partial(session, numero_cni, payload.recto.model_dump(exclude_unset=True))
        if payload.verso is not None:
            verso_updates = payload.verso.model_dump(exclude_unset=True)
            if update_verso_partial(session, numero_cni, verso_updates) is None:
                # Pas encore de ligne verso pour cette carte (ex. créée sans verso) : on la crée.
                verso_updates["numero_cni"] = numero_cni
                upsert_verso(session, {**CniVersoOut().model_dump(), **verso_updates})

        session.expire_all()
        recto = get_by_numero_cni(session, numero_cni)
        verso = recto.verso
        return CniDetail(
            recto=CniRectoOut.model_validate(recto),
            verso=CniVersoOut.model_validate(verso) if verso is not None else CniVersoOut(),
        )


@app.get("/stats", response_model=Stats)
def stats() -> Stats:
    """KPIs du tableau de bord : total de cartes, cartes ajoutées aujourd'hui,
    répartition par région."""
    with get_session() as session:
        return Stats(**get_stats(session))
