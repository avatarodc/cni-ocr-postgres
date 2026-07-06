"""Service FastAPI d'upload et d'extraction des données de la CNI sénégalaise."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from cni_ocr.config import TESSERACT_CMD
from cni_ocr.db.repository import get_by_numero_cni, list_recto, upsert_recto, upsert_verso
from cni_ocr.db.session import engine, get_session
from cni_ocr.pipeline import process_cni
from cni_ocr.schemas import CniExtractionResponse, CniRectoOut, CniVersoOut, HealthResponse

app = FastAPI(
    title="OCR CNI Sénégal",
    description="Extraction OCR + MRZ des champs de la CNI sénégalaise, persistance PostgreSQL.",
    version="0.1.0",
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


@app.get("/cni/{numero_cni}", response_model=CniRectoOut)
def get_cni(numero_cni: str) -> CniRectoOut:
    """Relit les champs recto d'une CNI déjà persistée. 404 si absente."""
    with get_session() as session:
        recto = get_by_numero_cni(session, numero_cni)
        if recto is None:
            raise HTTPException(status_code=404, detail=f"Aucune CNI enregistrée pour {numero_cni!r}")
        return CniRectoOut.model_validate(recto)


@app.get("/cni", response_model=list[CniRectoOut])
def list_cni(offset: int = 0, limit: int = 20) -> list[CniRectoOut]:
    """Liste paginée des CNI déjà persistées."""
    with get_session() as session:
        return [CniRectoOut.model_validate(r) for r in list_recto(session, offset, limit)]
