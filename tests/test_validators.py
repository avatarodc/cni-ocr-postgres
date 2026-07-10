"""Tests des validateurs/nettoyeurs de champs OCR."""
from __future__ import annotations

import datetime as dt

from cni_ocr.structuring.validators import (
    clean_code_pays,
    clean_numero_cni,
    clean_sexe,
    clean_text,
    parse_date_fr,
    parse_taille,
)


def test_clean_text_normalizes_whitespace_and_none():
    assert clean_text("  DIOP   Aminata ") == "DIOP Aminata"
    assert clean_text("   ") is None
    assert clean_text(None) is None


def test_clean_numero_cni_accepts_valid_digits():
    assert clean_numero_cni("1234567890123") == "1234567890123"


def test_clean_numero_cni_fixes_ocr_confusions():
    # 'O' et 'I' mal reconnus à la place de '0' et '1' par l'OCR.
    assert clean_numero_cni("12O456789O123") == "1204567890123"


def test_clean_numero_cni_rejects_wrong_length():
    assert clean_numero_cni("123") is None


def test_clean_sexe_normalizes_case():
    assert clean_sexe("m") == "M"
    assert clean_sexe("F") == "F"


def test_clean_sexe_rejects_invalid_value():
    assert clean_sexe("X") is None
    assert clean_sexe(None) is None


def test_parse_date_fr_accepts_standard_format():
    assert parse_date_fr("15/01/1990") == dt.date(1990, 1, 15)


def test_parse_date_fr_fixes_common_ocr_errors():
    assert parse_date_fr("15.O1-1990") == dt.date(1990, 1, 15)


def test_parse_date_fr_rejects_invalid_date():
    assert parse_date_fr("31/02/1990") is None
    assert parse_date_fr("not a date") is None


def test_parse_taille_accepts_comma_decimal():
    assert parse_taille("1,75") == 1.75


def test_parse_taille_accepts_centimeters_from_ocr():
    assert parse_taille("185cm") == 1.85
    assert parse_taille("185 cm") == 1.85


def test_parse_taille_rejects_out_of_range():
    assert parse_taille("12,0") is None
    assert parse_taille("999cm") is None


def test_clean_code_pays_accepts_three_letters():
    assert clean_code_pays("SEN") == "SEN"
    assert clean_code_pays("sen") == "SEN"


def test_clean_code_pays_rejects_ocr_garbage():
    # Cas réel : le label "Code pays" capté sur le bandeau "INFORMATIONS ELECTORALES".
    assert clean_code_pays("NFORMATIONS ELECTORALES") is None
    assert clean_code_pays("SE") is None
    assert clean_code_pays(None) is None
