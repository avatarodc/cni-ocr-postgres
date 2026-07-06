"""Extraction OCR des champs du verso et de la bande MRZ, par zones fixes calibrées.

Voir ocr/recto.py pour la justification du prétraitement (grayscale seul) et
config.py pour l'origine des zones. La bande MRZ est upscalée x2 avant OCR:
la police (OCR-B) y est nettement plus petite que le reste du texte imprimé.
"""
from __future__ import annotations

import re

import cv2
import numpy as np

from cni_ocr.config import MRZ_LINE_ZONES, VERSO_ZONES
from cni_ocr.ocr.engine import run_ocr
from cni_ocr.preprocessing.image_ops import crop_zone, load_image, resize_canonical, to_grayscale
from cni_ocr.structuring.validators import clean_text

_MRZ_WHITELIST = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<"

# (psm, whitelist) par champ — déterminés empiriquement sur l'échantillon réel.
_FIELD_OCR_CONFIG: dict[str, tuple[int, str | None]] = {
    "code_pays": (7, None),
    "numero_electeur": (7, "0123456789"),
    "region": (7, None),
    "departement": (7, None),
    "arrondissement": (7, None),
    "commune": (7, None),
    "lieu_vote": (6, None),
    "bureau": (8, "0123456789"),
    "nin": (7, None),
}

_NIN_RE = re.compile(r"[\d ]+")


def _prepare_image(path: str) -> np.ndarray:
    return to_grayscale(resize_canonical(load_image(path)))


def _clean_nin(raw: str) -> str | None:
    """Le champ NIN peut porter un artefact OCR en tête (bruit du filigrane) ;
    on ne garde que la sous-chaîne chiffres/espaces la plus longue."""
    matches = _NIN_RE.findall(raw)
    if not matches:
        return None
    candidate = max(matches, key=len).strip()
    return candidate or None


def extract_verso_fields(path: str) -> dict[str, object]:
    """Extrait et nettoie les champs texte du verso (hors MRZ).

    Renvoie un dict prêt pour upsert_verso (clés = colonnes de cni_verso,
    sans numero_cni ni les champs mrz_ligne*, ajoutés séparément par le
    pipeline après parsing MRZ)."""
    image = _prepare_image(path)

    raw: dict[str, str] = {}
    for field, zone in VERSO_ZONES.items():
        psm, whitelist = _FIELD_OCR_CONFIG[field]
        crop = crop_zone(image, zone)
        raw[field] = run_ocr(crop, psm=psm, whitelist=whitelist)

    return {
        "code_pays": clean_text(raw["code_pays"]),
        "numero_electeur": clean_text(raw["numero_electeur"]),
        "region": clean_text(raw["region"]),
        "departement": clean_text(raw["departement"]),
        "arrondissement": clean_text(raw["arrondissement"]),
        "commune": clean_text(raw["commune"]),
        "lieu_vote": clean_text(raw["lieu_vote"]),
        "bureau": clean_text(raw["bureau"]),
        "nin": _clean_nin(raw["nin"]),
    }


def extract_mrz_lines(path: str) -> tuple[str, str, str]:
    """Extrait les 3 lignes brutes de la zone MRZ (avant parsing TD1)."""
    image = _prepare_image(path)

    lines = []
    for line_name in ("ligne1", "ligne2", "ligne3"):
        crop = crop_zone(image, MRZ_LINE_ZONES[line_name])
        upscaled = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        lines.append(run_ocr(upscaled, psm=7, whitelist=_MRZ_WHITELIST))

    return lines[0], lines[1], lines[2]
