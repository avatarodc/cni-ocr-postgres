"""Tests du parseur MRZ TD1 — lignes construites à la main, indépendants de l'OCR."""
from __future__ import annotations

import datetime as dt

from cni_ocr.mrz.checksum import compute_check_digit
from cni_ocr.mrz.td1 import parse_td1


def _build_valid_mrz() -> tuple[str, str, str]:
    """Construit un triplet de lignes MRZ TD1 valides (checksums corrects)."""
    numero_document = "SE1234567"
    check_numero = compute_check_digit(numero_document)
    optionnel1 = "1234567890123".ljust(15, "<")
    line1 = f"ID{'SEN'}{numero_document}{check_numero}{optionnel1}"

    date_naissance = "900115"  # 1990-01-15
    check_naissance = compute_check_digit(date_naissance)
    sexe = "M"
    date_expiration = "300101"  # 2030-01-01
    check_expiration = compute_check_digit(date_expiration)
    nationalite = "SEN"
    optionnel2 = "<" * 11

    composite_input = (
        line1[5:30]
        + date_naissance
        + str(check_naissance)
        + date_expiration
        + str(check_expiration)
        + optionnel2
    )
    composite_check = compute_check_digit(composite_input)

    line2 = (
        f"{date_naissance}{check_naissance}{sexe}"
        f"{date_expiration}{check_expiration}{nationalite}{optionnel2}{composite_check}"
    )
    line3 = "SARR<<AMINATA<FATOU".ljust(30, "<")

    assert len(line1) == 30
    assert len(line2) == 30
    assert len(line3) == 30
    return line1, line2, line3


def test_parse_td1_valid_mrz_passes_all_checksums():
    line1, line2, line3 = _build_valid_mrz()

    result = parse_td1(line1, line2, line3)

    assert result.numero_document == "SE1234567"
    assert result.numero_document_valide is True
    assert result.date_naissance == dt.date(1990, 1, 15)
    assert result.date_naissance_valide is True
    assert result.sexe == "M"
    assert result.date_expiration == dt.date(2030, 1, 1)
    assert result.date_expiration_valide is True
    assert result.composite_valide is True
    assert result.nom == "SARR"
    assert result.prenoms == "AMINATA FATOU"
    assert result.erreurs == []


def test_parse_td1_detects_tampered_document_number():
    line1, line2, line3 = _build_valid_mrz()
    # Altère un chiffre du numéro de document sans recalculer le check digit.
    tampered_line1 = line1[:5] + "9" + line1[6:]

    result = parse_td1(tampered_line1, line2, line3)

    assert result.numero_document_valide is False
    assert "check digit du numéro de document invalide" in result.erreurs


def test_parse_td1_tolerates_short_ocr_line():
    line1, line2, line3 = _build_valid_mrz()
    # Simule une ligne MRZ tronquée par l'OCR (caractère manquant en fin de ligne).
    short_line3 = line3.rstrip("<")[:-1]

    result = parse_td1(line1, line2, short_line3)

    assert result.nom == "SARR"
