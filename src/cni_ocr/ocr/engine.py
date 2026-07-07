"""Wrapper pytesseract: centralise la configuration Tesseract (binaire, tessdata,
psm/oem, whitelist de caractères) pour que les modules recto/verso n'aient pas à
connaître ces détails d'infrastructure.
"""
from __future__ import annotations

import os

import cv2
import numpy as np
import pytesseract

from cni_ocr.config import TESSDATA_PREFIX, TESSERACT_CMD
from cni_ocr.preprocessing.image_ops import (
    isolate_card,
    load_image,
    resize_canonical,
    to_grayscale,
)

pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
# Nécessaire car fra.traineddata ne peut pas être copié dans l'installation
# Tesseract sous Program Files sans droits admin (voir README).
os.environ["TESSDATA_PREFIX"] = TESSDATA_PREFIX

_ROTATIONS: dict[int, int | None] = {
    0: None,
    90: cv2.ROTATE_90_CLOCKWISE,
    180: cv2.ROTATE_180,
    270: cv2.ROTATE_90_COUNTERCLOCKWISE,
}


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


def _text_confidence_score(image: np.ndarray) -> float:
    """Somme (confiance x longueur) des mots reconnus avec confiance > 60.

    Sert de proxy à "cette image est-elle dans le bon sens ?": une mauvaise
    orientation produit surtout du bruit basse confiance, alors qu'une bonne
    orientation fait ressortir de vrais mots à confiance élevée. Le seuil
    élimine le bruit de fond (filigrane, logo) qui peut être mal reconnu à
    n'importe quelle orientation.
    """
    data = pytesseract.image_to_data(image, lang="fra", config="--psm 11", output_type=pytesseract.Output.DICT)
    total = 0.0
    for conf, text in zip(data["conf"], data["text"]):
        text = text.strip()
        if float(conf) > 60 and len(text) >= 2:
            total += float(conf) * len(text)
    return total


def correct_orientation(image: np.ndarray) -> np.ndarray:
    """Corrige une rotation de 0/90/180/270° en choisissant l'orientation qui
    maximise `_text_confidence_score` (cf. docstring).

    Nécessaire car les photos de CNI sont parfois prises carte tournée (portrait),
    et la détection d'orientation native de Tesseract (`image_to_osd`) échoue de
    façon peu fiable sur le filigrane chargé de cette carte (testé empiriquement).
    Coût: 4 passes OCR pleine page par image, acceptable pour ce volume (pas un
    pipeline temps réel).
    """
    candidates = {
        angle: (cv2.rotate(image, code) if code is not None else image)
        for angle, code in _ROTATIONS.items()
    }
    best_angle = max(candidates, key=lambda angle: _text_confidence_score(candidates[angle]))
    return candidates[best_angle]


def prepare_card_image(path: str) -> np.ndarray:
    """Charge une photo de CNI et la ramène à un cadre standard exploitable
    par les zones de crop calibrées (config.py), quels que soient la distance,
    l'angle et l'orientation de la prise de vue :

    1. redimensionnement à une largeur de travail commune (pour un contour
       detection stable, indépendant de la résolution native de la photo) ;
    2. isolement + redressement en perspective de la carte (`isolate_card`) —
       à ce stade la sortie peut être "portrait" si la carte était tournée ;
    3. renormalisation de la largeur (la rotation à l'étape 5 peut inverser
       largeur/hauteur, d'où un 2e passage à la fin) ;
    4. passage en niveaux de gris (le débruitage/contraste dégradent l'OCR sur
       des photos déjà nettes, cf. tests empiriques jour 1 — volontairement
       omis) ;
    5. correction de la rotation résiduelle (0/90/180/270°) — `correct_orientation` ;
    6. renormalisation finale de la largeur, pour que les zones de crop
       (toujours calibrées sur un cadre paysage) s'appliquent correctement.
    """
    image = resize_canonical(load_image(path))
    image = isolate_card(image)
    image = resize_canonical(image)
    gray = to_grayscale(image)
    gray = correct_orientation(gray)
    return resize_canonical(gray)
