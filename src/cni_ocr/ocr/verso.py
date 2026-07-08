"""Extraction OCR des champs du verso de la CNI.

Approche hybride:
- Champs texte (code pays, région, NIN, etc.) : détection de texte (EasyOCR)
  + appariement label -> valeur (voir ocr/recto.py pour la justification —
  même limite des zones fixes constatée sur ces champs).
- Zone MRZ : reste sur Tesseract + zones fixes relatives (MRZ_LINE_ZONES).
  Contrairement aux autres champs, la position de la MRZ est structurellement
  fixe (toujours les 3 dernières lignes en bas de la carte, quel que soit le
  contenu au-dessus — ex. carte "non inscrite au fichier électoral" avec
  moins de champs) : une zone relative reste donc fiable ici. EasyOCR n'a par
  ailleurs pas été entraîné sur la police MRZ (OCR-B), Tesseract avec
  whitelist stricte s'en sort mieux (validé empiriquement).
"""
from __future__ import annotations

import re

import cv2

from cni_ocr.config import MRZ_LINE_ZONES, VERSO_LABEL_KEYWORDS
from cni_ocr.ocr.detection_engine import detect_text
from cni_ocr.ocr.engine import prepare_card_image, run_ocr
from cni_ocr.ocr.text_box import extract_labeled_fields
from cni_ocr.preprocessing.image_ops import crop_zone
from cni_ocr.structuring.validators import clean_text

_MRZ_WHITELIST = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<"
_NIN_RE = re.compile(r"[\d ]+")


def _clean_nin(raw: str | None) -> str | None:
    """Le champ NIN peut porter un artefact OCR résiduel ; on ne garde que la
    sous-chaîne chiffres/espaces la plus longue."""
    if raw is None:
        return None
    matches = _NIN_RE.findall(raw)
    if not matches:
        return None
    candidate = max(matches, key=len).strip()
    return candidate or None


def extract_verso_fields(path: str) -> dict[str, object]:
    """Extrait et nettoie les champs texte du verso (hors MRZ).

    Renvoie un dict prêt pour upsert_verso (clés = colonnes de cni_verso,
    sans numero_cni ni les champs mrz_ligne*, ajoutés séparément par le
    pipeline après parsing MRZ). Les champs électoraux (région, département,
    ...) peuvent être absents si le label associé n'est pas trouvé — cas
    normal pour une carte "non inscrite au fichier électoral"."""
    image = prepare_card_image(path)
    boxes = detect_text(image)
    raw = extract_labeled_fields(boxes, VERSO_LABEL_KEYWORDS)

    cleaned = {field: clean_text(value) for field, value in raw.items()}
    cleaned["nin"] = _clean_nin(cleaned["nin"])
    return cleaned


def extract_mrz_lines(path: str) -> tuple[str, str, str]:
    """Extrait les 3 lignes brutes de la zone MRZ (avant parsing TD1)."""
    image = prepare_card_image(path)

    lines = []
    for line_name in ("ligne1", "ligne2", "ligne3"):
        crop = crop_zone(image, MRZ_LINE_ZONES[line_name])
        upscaled = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        lines.append(run_ocr(upscaled, psm=7, whitelist=_MRZ_WHITELIST))

    return lines[0], lines[1], lines[2]
