"""Tests du calcul/validation de check digit ICAO 9303 — en particulier la
tolérance aux caractères mal lus par l'OCR (jamais d'exception)."""
from __future__ import annotations

from cni_ocr.mrz.checksum import check_digit_is_valid, compute_check_digit


def test_check_digit_is_valid_accepts_correct_digit():
    data = "SE1234567"
    check = str(compute_check_digit(data))
    assert check_digit_is_valid(data, check) is True


def test_check_digit_is_valid_rejects_wrong_digit():
    data = "SE1234567"
    correct = compute_check_digit(data)
    wrong = str((correct + 1) % 10)
    assert check_digit_is_valid(data, wrong) is False


def test_check_digit_is_valid_treats_ocr_misread_letter_as_invalid_not_crash():
    # Reproduit un crash 500 réel observé en production: l'OCR lit parfois une
    # lettre ('H', 'Y') à la position du check digit à la place d'un chiffre.
    # int('H') lève ValueError si non protégé — ici on veut juste "invalide".
    assert check_digit_is_valid("SE1234567", "H") is False
    assert check_digit_is_valid("SE1234567", "Y") is False


def test_check_digit_is_valid_treats_malformed_data_as_invalid_not_crash():
    # Un caractère hors A-Z/0-9/'<' dans `data` (ex. accent résiduel d'OCR)
    # ne doit pas non plus faire planter le calcul du check digit attendu.
    assert check_digit_is_valid("SE12É4567", "3") is False


def test_check_digit_is_valid_accepts_filler_character():
    data = "<<<<<<<<<"
    assert check_digit_is_valid(data, "0") is True
