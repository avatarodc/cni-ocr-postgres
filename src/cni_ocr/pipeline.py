"""Orchestration complète: image recto+verso -> champs structurés + MRZ validée.

Ne fait aucune persistance (SRP): renvoie un dict prêt à être sérialisé (API)
ou upserté en base (repository), laissant à l'appelant la décision de
persister ou non (cf. FastAPI POST /extract, param `persist`).
"""
from __future__ import annotations

from cni_ocr.mrz.td1 import parse_td1
from cni_ocr.ocr.recto import extract_recto_fields
from cni_ocr.ocr.verso import extract_mrz_lines, extract_verso_fields
from cni_ocr.structuring.normalize import cross_validate


def process_cni(recto_path: str, verso_path: str) -> dict[str, object]:
    """Exécute le pipeline complet et renvoie:
    {"recto": {...}, "verso": {...}, "warnings": [...]}

    `verso["numero_cni"]` est renseigné (clé étrangère vers cni_recto) et
    `verso["mrz_ligne1/2/3"]` contient les lignes brutes OCRisées (avant
    normalisation), pour permettre un audit même si le parsing TD1 échoue.
    """
    recto = extract_recto_fields(recto_path)
    verso = extract_verso_fields(verso_path)

    ligne1, ligne2, ligne3 = extract_mrz_lines(verso_path)
    mrz = parse_td1(ligne1, ligne2, ligne3)

    warnings = cross_validate(recto, verso, mrz)

    verso["numero_cni"] = recto.get("numero_cni")
    verso["mrz_ligne1"] = ligne1
    verso["mrz_ligne2"] = ligne2
    verso["mrz_ligne3"] = ligne3

    return {"recto": recto, "verso": verso, "warnings": warnings}
