"""Extraction OCR des champs du recto de la CNI, par zones fixes calibrées.

Chaque champ a un mode de segmentation (psm) et une whitelist de caractères
adaptés à sa nature (texte libre, ligne unique, caractère unique, chiffres) —
déterminés empiriquement sur l'échantillon réel disponible
(data/samples/recto/sample01_recto.jpeg). Voir config.py pour le détail des
zones et leur origine.
"""
from __future__ import annotations

import numpy as np

from cni_ocr.config import RECTO_ZONES
from cni_ocr.ocr.engine import run_ocr
from cni_ocr.preprocessing.image_ops import crop_zone, load_image, resize_canonical, to_grayscale
from cni_ocr.structuring.validators import (
    clean_numero_cni,
    clean_sexe,
    clean_text,
    parse_date_fr,
    parse_taille,
)

# (psm, whitelist) par champ — déterminés empiriquement (voir docstring module).
_FIELD_OCR_CONFIG: dict[str, tuple[int, str | None]] = {
    "numero_cni": (7, "0123456789"),
    "prenom": (7, None),
    "nom": (7, None),
    "sexe": (13, "MF"),
    "taille": (7, "0123456789cm"),
    "lieu_naissance": (7, None),
    "date_delivrance": (7, "0123456789/"),
    "date_expiration": (7, "0123456789/"),
    "centre_enregistrement": (6, None),
    "adresse_domicile": (6, None),
}


def _prepare_image(path: str) -> np.ndarray:
    """Grayscale + redimensionnement canonique seulement.

    Empiriquement (voir tests manuels jour 1), le débruitage/contraste (CLAHE +
    bilateral filter) et le redressement dégradent l'OCR sur des photos déjà
    nettes et bien cadrées: ils accentuent le filigrane de fond au lieu de
    l'atténuer. On les réserve donc aux images de moins bonne qualité (cf.
    preprocess_card, non utilisé ici par défaut).
    """
    return to_grayscale(resize_canonical(load_image(path)))


def extract_recto_fields(path: str) -> dict[str, object]:
    """Extrait et valide les champs du recto. Renvoie un dict prêt pour upsert_recto
    (clés = colonnes de cni_recto), avec des valeurs `None` pour les champs non
    reconnus plutôt que des valeurs incertaines."""
    image = _prepare_image(path)

    raw: dict[str, str] = {}
    for field, zone in RECTO_ZONES.items():
        psm, whitelist = _FIELD_OCR_CONFIG[field]
        crop = crop_zone(image, zone)
        raw[field] = run_ocr(crop, psm=psm, whitelist=whitelist)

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
