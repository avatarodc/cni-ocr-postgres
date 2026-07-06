"""Configuration centrale du pipeline: chemins Tesseract, connexion DB, zones de crop.

Les zones sont exprimées en coordonnées relatives (0.0-1.0) par rapport à une image
redimensionnée à une largeur canonique (voir preprocessing.image_ops.resize_canonical),
pour rester valides quelle que soit la résolution d'origine de la photo/scan.

Calibrées visuellement (grille de repères superposée) sur data/samples/{recto,verso}/
sample01_*.jpeg — le seul échantillon disponible au jour 0. Ces coordonnées sont donc
optimisées pour ce cadrage précis (photo recto/verso bien alignée, carte occupant la
quasi-totalité du cadre) ; il faudra les élargir légèrement (marge de tolérance) ou les
recalibrer par échantillon si les futures photos sont cadrées différemment — point à
vérifier dès qu'un 2e jeu d'images sera disponible.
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


RECTO_ZONES: dict[str, RelativeZone] = {
    "numero_cni": RelativeZone(0.33, 0.225, 0.75, 0.285),
    "prenom": RelativeZone(0.33, 0.325, 0.62, 0.380),
    "nom": RelativeZone(0.33, 0.405, 0.60, 0.460),
    "sexe": RelativeZone(0.590, 0.499, 0.625, 0.540),
    "taille": RelativeZone(0.700, 0.499, 0.805, 0.540),
    "lieu_naissance": RelativeZone(0.330, 0.591, 0.425, 0.628),
    "date_delivrance": RelativeZone(0.330, 0.671, 0.480, 0.714),
    "date_expiration": RelativeZone(0.595, 0.671, 0.735, 0.714),
    "centre_enregistrement": RelativeZone(0.33, 0.750, 0.85, 0.810),
    "adresse_domicile": RelativeZone(0.33, 0.845, 0.72, 0.905),
}

VERSO_ZONES: dict[str, RelativeZone] = {
    "code_pays": RelativeZone(0.05, 0.095, 0.13, 0.135),
    "numero_electeur": RelativeZone(0.28, 0.150, 0.52, 0.205),
    "region": RelativeZone(0.05, 0.225, 0.23, 0.265),
    "departement": RelativeZone(0.45, 0.245, 0.68, 0.290),
    "arrondissement": RelativeZone(0.05, 0.330, 0.32, 0.375),
    "commune": RelativeZone(0.05, 0.415, 0.22, 0.460),
    "lieu_vote": RelativeZone(0.05, 0.500, 0.48, 0.540),
    "bureau": RelativeZone(0.65, 0.500, 0.78, 0.540),
    "nin": RelativeZone(0.40, 0.585, 0.68, 0.625),
}

MRZ_LINE_ZONES: dict[str, RelativeZone] = {
    "ligne1": RelativeZone(0.02, 0.665, 0.99, 0.722),
    "ligne2": RelativeZone(0.02, 0.743, 0.99, 0.803),
    "ligne3": RelativeZone(0.02, 0.820, 0.99, 0.880),
}
