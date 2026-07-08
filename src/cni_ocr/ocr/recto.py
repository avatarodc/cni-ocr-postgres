"""Extraction OCR des champs du recto de la CNI par détection de texte (EasyOCR)
+ appariement label -> valeur, plutôt que des zones de crop fixes.

Historique: la première version utilisait des zones de crop calibrées à la
main (RECTO_ZONES dans config.py). Elle ne généralisait pas: calée sur le
cadrage d'une seule photo, elle échouait totalement sur une 2e carte prise à
une distance/un angle différents. EasyOCR détecte le texte automatiquement où
qu'il soit sur l'image, ce qui rend l'extraction indépendante du cadrage —
seul le recadrage/redressement de la carte elle-même (ocr.engine.prepare_card_image)
reste nécessaire.
"""
from __future__ import annotations

from cni_ocr.config import RECTO_DECOY_LABEL_KEYWORDS, RECTO_LABEL_KEYWORDS
from cni_ocr.ocr.detection_engine import detect_text
from cni_ocr.ocr.engine import prepare_card_image
from cni_ocr.ocr.text_box import extract_labeled_fields
from cni_ocr.structuring.validators import (
    clean_numero_cni,
    clean_sexe,
    clean_text,
    parse_date_fr,
    parse_taille,
)


def extract_recto_fields(path: str) -> dict[str, object]:
    """Extrait et valide les champs du recto. Renvoie un dict prêt pour upsert_recto
    (clés = colonnes de cni_recto), avec des valeurs `None` pour les champs non
    reconnus plutôt que des valeurs incertaines."""
    image = prepare_card_image(path)
    boxes = detect_text(image)
    # "lieu_naissance": trop proche de "date de naissance" (2 mots/3 communs)
    # pour risquer un repli approximatif — voir text_box.find_label_box.
    raw = extract_labeled_fields(
        boxes,
        RECTO_LABEL_KEYWORDS,
        no_fuzzy_fields=frozenset({"lieu_naissance"}),
        decoy_label_keywords=RECTO_DECOY_LABEL_KEYWORDS,
    )

    return {
        "numero_cni": clean_numero_cni(raw["numero_cni"]),
        "prenom": clean_text(raw["prenom"]),
        "nom": clean_text(raw["nom"]),
        "sexe": clean_sexe(raw["sexe"]),
        "taille": parse_taille(raw["taille"]),
        "lieu_naissance": clean_text(raw["lieu_naissance"]),
        "date_delivrance": parse_date_fr(raw["date_delivrance"]),
        "date_expiration": parse_date_fr(raw["date_expiration"]),
        "centre_enregistrement": clean_text(raw["centre_enregistrement"]),
        "adresse_domicile": clean_text(raw["adresse_domicile"]),
    }
