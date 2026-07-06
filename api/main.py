"""Service FastAPI d'upload et d'extraction des données de la CNI sénégalaise.

Seul GET /health est implémenté à ce stade (jour 0 : infra + scaffolding).
POST /extract et GET /cni/{numero_cni} seront ajoutés au jour 3-4 du plan de
travail, une fois le pipeline OCR/MRZ (src/cni_ocr/pipeline.py) disponible —
volontairement non stubbés ici pour éviter du code mort/pseudo-code.
"""
from __future__ import annotations

import shutil

from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from cni_ocr.config import TESSERACT_CMD
from cni_ocr.db.session import engine
from cni_ocr.schemas import HealthResponse

app = FastAPI(
    title="OCR CNI Sénégal",
    description="Extraction OCR + MRZ des champs de la CNI sénégalaise, persistance PostgreSQL.",
    version="0.1.0",
)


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
