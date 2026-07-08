"""Wrapper EasyOCR: détection + reconnaissance de texte sans zones fixes.

Remplace la stratégie "zones de crop fixes calibrées" (fragile aux variations
de cadrage/distance/angle photo, cf. rapport) par une détection automatique
de tout le texte de l'image, puis un appariement label -> valeur par position
(cni_ocr.ocr.text_box). Le modèle de détection/reconnaissance est pré-entraîné
(EasyOCR, CRAFT + CRNN) — aucun entraînement custom, conforme à l'énoncé qui
autorise explicitement EasyOCR comme alternative à Tesseract.
"""
from __future__ import annotations

import numpy as np

from cni_ocr.ocr.text_box import TextBox

_reader = None  # instancié à la demande: le chargement du modèle est coûteux (~2-5s)


def get_reader():
    """Instancie (une seule fois, réutilisée) le lecteur EasyOCR français."""
    global _reader
    if _reader is None:
        import easyocr

        _reader = easyocr.Reader(["fr"], gpu=False)
    return _reader


def detect_text(image: np.ndarray, *, min_confidence: float = 0.3) -> list[TextBox]:
    """Détecte tout le texte présent sur l'image et renvoie des `TextBox` en
    coordonnées normalisées (0.0-1.0), triées par position de lecture
    (haut vers bas, gauche vers droite) pour que `find_label_box` (premier
    match = le bon) fonctionne correctement.
    """
    height, width = image.shape[:2]
    reader = get_reader()
    results = reader.readtext(image)

    boxes = []
    for bbox, text, confidence in results:
        if confidence < min_confidence or not text.strip():
            continue
        xs = [point[0] for point in bbox]
        ys = [point[1] for point in bbox]
        boxes.append(
            TextBox(
                text=text.strip(),
                confidence=confidence,
                x0=min(xs) / width,
                y0=min(ys) / height,
                x1=max(xs) / width,
                y1=max(ys) / height,
            )
        )

    boxes.sort(key=lambda box: (round(box.y0, 2), box.x0))
    return boxes
