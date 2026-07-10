"""Croisement des valeurs OCR (recto/verso) avec la zone MRZ.

La MRZ porte ses propres chiffres de contrôle (ICAO 9303) alors que les champs
imprimés OCRisés n'en ont aucun: en cas de désaccord, on fait confiance à la
MRZ uniquement si son check digit associé est valide, sinon on conserve la
valeur OCR et on signale le désaccord (`warnings`) plutôt que de trancher
silencieusement.
"""
from __future__ import annotations

from cni_ocr.mrz.td1 import Td1ParseResult


def cross_validate(
    recto: dict[str, object], verso: dict[str, object], mrz: Td1ParseResult
) -> list[str]:
    """Complète/corrige `recto` et `verso` en place à partir de la MRZ et
    renvoie la liste des avertissements (désaccords, champs MRZ invalides)."""
    warnings: list[str] = []

    if mrz.erreurs:
        warnings.extend(f"MRZ: {erreur}" for erreur in mrz.erreurs)

    _cross_check_numero_cni(recto, mrz, warnings)
    _cross_check_sexe(recto, mrz, warnings)
    _cross_check_date_expiration(recto, mrz, warnings)

    if not verso.get("nin") and mrz.optionnel1:
        verso["nin"] = mrz.optionnel1

    # La MRZ (ligne 1, positions 2-4) porte le code pays émetteur de façon
    # fiable : on l'utilise en repli quand l'OCR du recto n'a pas pu le lire.
    if not verso.get("code_pays"):
        mrz_code = (mrz.code_pays or "").strip().upper()
        if len(mrz_code) == 3 and mrz_code.isalpha():
            verso["code_pays"] = mrz_code

    return warnings


def _cross_check_numero_cni(recto: dict[str, object], mrz: Td1ParseResult, warnings: list[str]) -> None:
    """Le champ MRZ `numero_document` fait 9 caractères (largeur fixe du
    format ICAO TD1), alors que le numéro imprimé sur la CNI sénégalaise en
    fait 17-18 : la MRZ encode systématiquement les 9 premiers chiffres du
    numéro complet, jamais le numéro complet lui-même (vérifié empiriquement
    sur plusieurs cartes réelles). Les deux valeurs ne sont donc jamais
    directement substituables : on les compare en préfixe, et on ne remplace
    JAMAIS l'OCR par la MRZ (qui serait alors une régression — un numéro
    tronqué remplaçant un numéro complet et correct), seulement l'inverse
    (compléter un OCR manquant)."""
    ocr_value = recto.get("numero_cni")
    mrz_value = mrz.numero_document or None

    if ocr_value and mrz_value:
        if not ocr_value.startswith(mrz_value):
            if mrz.numero_document_valide:
                warnings.append(
                    f"numero_cni: préfixe MRZ ({mrz_value}) absent du numéro OCR ({ocr_value}), OCR conservé"
                )
            else:
                warnings.append(
                    f"numero_cni: désaccord OCR ({ocr_value}) / MRZ ({mrz_value}), OCR conservé (checksum MRZ invalide)"
                )
    elif not ocr_value and mrz_value and mrz.numero_document_valide:
        recto["numero_cni"] = mrz_value


def _cross_check_sexe(recto: dict[str, object], mrz: Td1ParseResult, warnings: list[str]) -> None:
    ocr_value = recto.get("sexe")
    mrz_value = mrz.sexe

    if ocr_value and mrz_value and ocr_value != mrz_value:
        warnings.append(f"sexe: désaccord OCR ({ocr_value}) / MRZ ({mrz_value}), OCR conservé")
    elif not ocr_value and mrz_value:
        recto["sexe"] = mrz_value


def _cross_check_date_expiration(recto: dict[str, object], mrz: Td1ParseResult, warnings: list[str]) -> None:
    ocr_value = recto.get("date_expiration")
    mrz_value = mrz.date_expiration

    if ocr_value and mrz_value and ocr_value != mrz_value:
        if mrz.date_expiration_valide:
            warnings.append(
                f"date_expiration: désaccord OCR ({ocr_value}) / MRZ ({mrz_value}), MRZ retenu (checksum valide)"
            )
            recto["date_expiration"] = mrz_value
        else:
            warnings.append(
                f"date_expiration: désaccord OCR ({ocr_value}) / MRZ ({mrz_value}), OCR conservé (checksum MRZ invalide)"
            )
    elif not ocr_value and mrz_value and mrz.date_expiration_valide:
        recto["date_expiration"] = mrz_value
