"""Wrapper pytesseract: centralise la configuration Tesseract (binaire, tessdata,
psm/oem, whitelist de caractères) pour que les modules recto/verso n'aient pas à
connaître ces détails d'infrastructure.
"""
from __future__ import annotations

import os

import numpy as np
import pytesseract

from cni_ocr.config import TESSDATA_PREFIX, TESSERACT_CMD

pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
# Nécessaire car fra.traineddata ne peut pas être copié dans l'installation
# Tesseract sous Program Files sans droits admin (voir README).
os.environ["TESSDATA_PREFIX"] = TESSDATA_PREFIX


def run_ocr(image: np.ndarray, *, lang: str = "fra", psm: int = 7, whitelist: str | None = None) -> str:
    """Exécute Tesseract sur une image (déjà recadrée/prétraitée) et renvoie le
    texte brut nettoyé des retours à la ligne superflus.

    `psm` (page segmentation mode) : 7 = ligne unique (valeur d'un champ),
    6 = bloc de texte (adresse multi-mots), 8 = mot unique + whitelist stricte
    (dates/numéros). `whitelist` ne doit pas contenir d'espace: pytesseract
    découpe la chaîne de config par espaces (shlex) sans gérer les guillemets
    de façon fiable sous Windows — l'espacement des mots est de toute façon
    géré nativement par Tesseract, pas besoin de l'inclure dans la whitelist.
    """
    config_parts = [f"--oem 3 --psm {psm}"]
    if whitelist:
        config_parts.append(f"-c tessedit_char_whitelist={whitelist}")
    config = " ".join(config_parts)

    raw = pytesseract.image_to_string(image, lang=lang, config=config)
    return raw.strip()
