"""Configuration centrale du pipeline: chemins Tesseract, connexion DB, zones de crop.

Les zones sont exprimées en coordonnées relatives (0.0-1.0) par rapport à une image
recadrée et redressée à une largeur canonique (voir preprocessing.image_ops.resize_canonical),
pour rester valides quelle que soit la résolution d'origine de la photo/scan.
Elles seront calibrées via scripts/calibrate_zones.py une fois de vraies images disponibles ;
les valeurs ci-dessous sont des placeholders à ajuster au jour 1.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import NamedTuple

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[2]

TESSERACT_CMD = os.environ.get("TESSERACT_CMD", r"C:\Program Files\Tesseract-OCR\tesseract.exe")
TESSDATA_PREFIX = os.environ.get("TESSDATA_PREFIX", str(PROJECT_ROOT / "tessdata"))

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg2://postgres@127.0.0.1:5432/cni_db")

CANONICAL_WIDTH = 1200


class RelativeZone(NamedTuple):
    """Rectangle exprimé en fractions (0.0-1.0) de la largeur/hauteur canonique."""

    x0: float
    y0: float
    x1: float
    y1: float


# Placeholders — à recalibrer avec scripts/calibrate_zones.py sur les vraies images (jour 1).
RECTO_ZONES: dict[str, RelativeZone] = {
    "numero_cni": RelativeZone(0.55, 0.08, 0.98, 0.15),
    "prenom": RelativeZone(0.35, 0.20, 0.90, 0.27),
    "nom": RelativeZone(0.35, 0.13, 0.90, 0.20),
    "sexe": RelativeZone(0.35, 0.27, 0.55, 0.33),
    "taille": RelativeZone(0.60, 0.27, 0.90, 0.33),
    "lieu_naissance": RelativeZone(0.35, 0.33, 0.90, 0.40),
    "date_delivrance": RelativeZone(0.35, 0.40, 0.65, 0.46),
    "date_expiration": RelativeZone(0.65, 0.40, 0.98, 0.46),
    "centre_enregistrement": RelativeZone(0.35, 0.46, 0.98, 0.53),
    "adresse_domicile": RelativeZone(0.35, 0.53, 0.98, 0.62),
}

VERSO_ZONES: dict[str, RelativeZone] = {
    "code_pays": RelativeZone(0.05, 0.05, 0.25, 0.11),
    "numero_electeur": RelativeZone(0.30, 0.05, 0.75, 0.11),
    "region": RelativeZone(0.05, 0.12, 0.50, 0.18),
    "departement": RelativeZone(0.50, 0.12, 0.98, 0.18),
    "arrondissement": RelativeZone(0.05, 0.19, 0.50, 0.25),
    "commune": RelativeZone(0.50, 0.19, 0.98, 0.25),
    "lieu_vote": RelativeZone(0.05, 0.26, 0.60, 0.32),
    "bureau": RelativeZone(0.60, 0.26, 0.98, 0.32),
    "nin": RelativeZone(0.05, 0.33, 0.50, 0.39),
}

MRZ_ZONE = RelativeZone(0.02, 0.80, 0.98, 1.00)
