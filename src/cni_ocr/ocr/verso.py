"""Extraction OCR des champs du verso de la CNI.

Approche hybride :
- Champs texte (code pays, région, NIN, etc.) : détection de texte (EasyOCR)
  + appariement label -> valeur (voir ocr/recto.py pour la justification).
- Zone MRZ : la reconnaissance des caractères reste sur Tesseract (police
  OCR-B non couverte par EasyOCR, whitelist stricte plus fiable), mais sa
  LOCALISATION est désormais dynamique elle aussi (`_locate_mrz_band`),
  plutôt qu'une zone relative fixe. Une zone fixe supposait que la carte
  occupe toujours la même portion du cadre après prétraitement — ça a
  échoué dès qu'une photo a mis en défaut l'isolement automatique de la
  carte (bord à faible contraste, marge de papier variable autour de la
  carte) : la bande MRZ attendue tombait alors sur du texte quelconque, ou
  sur du vide. La localiser via les boîtes déjà détectées par EasyOCR (qui,
  elle, ne dépend pas d'une position fixe) règle le problème à la racine.
"""
from __future__ import annotations

import re

import cv2

from cni_ocr.config import RelativeZone, VERSO_LABEL_KEYWORDS
from cni_ocr.ocr.detection_engine import detect_text
from cni_ocr.ocr.engine import prepare_card_image, run_ocr
from cni_ocr.ocr.text_box import TextBox, extract_labeled_fields
from cni_ocr.preprocessing.image_ops import crop_zone
from cni_ocr.structuring.validators import clean_code_pays, clean_text

_MRZ_WHITELIST = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<"
_NIN_RE = re.compile(r"[\d ]+")

_MRZ_CHAR_RE = re.compile(r"^[A-Z0-9<]+$")
_MIN_MRZ_LINE_LENGTH = 15  # tolère une ligne MRZ partiellement détectée/coupée
_FALLBACK_MRZ_ZONE = RelativeZone(0.0, 0.65, 1.0, 1.0)  # bande basse, si EasyOCR ne détecte aucune ligne MRZ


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
    cleaned["code_pays"] = clean_code_pays(cleaned.get("code_pays"))
    return cleaned


_MIN_MRZ_DIGIT_OR_FILLER = 2  # cf. docstring _looks_like_mrz_line


def _looks_like_mrz_line(text: str) -> bool:
    """Une ligne MRZ est composée uniquement de A-Z, 0-9 et '<', fait au
    moins une quinzaine de caractères, et contient au moins 2 chiffres ou
    '<'. Cette dernière condition est nécessaire : une phrase ordinaire tout
    en majuscules présente sur certaines cartes (ex. "PERSONNE NON INSCRITE
    SUR LE FICHIER ELECTORAL") est composée uniquement de lettres A-Z et
    satisferait sinon le test — aucune vraie ligne MRZ n'est purement
    alphabétique (dates, numéros, ou au moins un séparateur '<' entre nom et
    prénoms)."""
    candidate = text.replace(" ", "")
    if len(candidate) < _MIN_MRZ_LINE_LENGTH or not _MRZ_CHAR_RE.match(candidate):
        return False
    digit_or_filler_count = sum(1 for c in candidate if c.isdigit() or c == "<")
    return digit_or_filler_count >= _MIN_MRZ_DIGIT_OR_FILLER


def _locate_mrz_band(boxes: list[TextBox]) -> RelativeZone | None:
    """Localise la bande MRZ à partir de la première ligne MRZ détectée par
    EasyOCR dans la moitié basse de la carte (garde-fou positionnel
    supplémentaire, la MRZ n'apparaît jamais ailleurs).

    Étend la bande jusqu'au bord bas de l'image plutôt que de la borner sur
    la dernière ligne détectée : EasyOCR détecte souvent seulement 1 ou 2 des
    3 lignes MRZ (la ligne du milieu, dense en chiffres sans séparation en
    mots, est fréquemment ratée) — border la bande sur les seules lignes
    reconnues couperait alors les lignes manquantes, qui sont réellement
    présentes juste en dessous. La MRZ étant structurellement le dernier
    élément imprimé en bas de la carte, étendre jusqu'à 1.0 est sans risque.
    """
    mrz_boxes = [b for b in boxes if b.y0 > 0.5 and _looks_like_mrz_line(b.text)]
    if not mrz_boxes:
        return None
    y0 = min(b.y0 for b in mrz_boxes)
    return RelativeZone(0.0, max(0.0, y0 - 0.03), 1.0, 1.0)


def extract_mrz_lines(path: str) -> tuple[str, str, str]:
    """Localise puis extrait les 3 lignes brutes de la zone MRZ (avant parsing
    TD1). En repli, si EasyOCR ne détecte aucune ligne ressemblant à de la
    MRZ, retombe sur une zone relative fixe (bande basse de la carte) plutôt
    que d'abandonner."""
    image = prepare_card_image(path)
    boxes = detect_text(image)
    zone = _locate_mrz_band(boxes) or _FALLBACK_MRZ_ZONE

    crop = crop_zone(image, zone)
    upscaled = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    raw_text = run_ocr(upscaled, psm=6, whitelist=_MRZ_WHITELIST)

    lines = [line for line in raw_text.splitlines() if line.strip()]
    lines = (lines + ["", "", ""])[:3]
    return lines[0], lines[1], lines[2]
