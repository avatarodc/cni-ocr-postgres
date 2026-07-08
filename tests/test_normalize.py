"""Tests du croisement OCR/MRZ (structuring/normalize.py)."""
from __future__ import annotations

import datetime as dt

from cni_ocr.mrz.td1 import Td1ParseResult
from cni_ocr.structuring.normalize import cross_validate


def _mrz(**overrides) -> Td1ParseResult:
    defaults = dict(
        code_document="ID",
        code_pays="SEN",
        numero_document="",
        numero_document_valide=False,
        date_naissance=None,
        date_naissance_valide=False,
        sexe=None,
        date_expiration=None,
        date_expiration_valide=False,
        nationalite="SEN",
        nom="",
        prenoms="",
        optionnel1="",
        composite_valide=False,
        erreurs=[],
    )
    defaults.update(overrides)
    return Td1ParseResult(**defaults)


def test_numero_cni_mrz_prefix_never_overwrites_full_ocr_value():
    # Le champ MRZ numero_document (9 caractères, format ICAO TD1 fixe) encode
    # toujours un préfixe du numéro complet imprimé (17-18 chiffres) sur la
    # CNI sénégalaise, jamais le numéro complet — même avec un checksum
    # valide, la valeur OCR complète ne doit jamais être remplacée par ce
    # préfixe plus court.
    recto = {"numero_cni": "10119980302000037", "sexe": None, "date_expiration": None}
    mrz = _mrz(numero_document="101199803", numero_document_valide=True)

    warnings = cross_validate(recto, {}, mrz)

    assert recto["numero_cni"] == "10119980302000037"
    assert not any("MRZ retenu" in w for w in warnings)


def test_numero_cni_real_mismatch_is_flagged_not_silently_kept():
    recto = {"numero_cni": "10119980302000037", "sexe": None, "date_expiration": None}
    mrz = _mrz(numero_document="999999999", numero_document_valide=True)

    warnings = cross_validate(recto, {}, mrz)

    assert recto["numero_cni"] == "10119980302000037"
    assert any("préfixe MRZ" in w for w in warnings)


def test_numero_cni_missing_ocr_is_completed_from_valid_mrz():
    recto = {"numero_cni": None, "sexe": None, "date_expiration": None}
    mrz = _mrz(numero_document="101199803", numero_document_valide=True)

    cross_validate(recto, {}, mrz)

    assert recto["numero_cni"] == "101199803"


def test_sexe_disagreement_keeps_ocr_and_warns():
    recto = {"numero_cni": None, "sexe": "M", "date_expiration": None}
    mrz = _mrz(sexe="F")

    warnings = cross_validate(recto, {}, mrz)

    assert recto["sexe"] == "M"
    assert any("sexe" in w for w in warnings)


def test_date_expiration_valid_mrz_overrides_ocr_disagreement():
    recto = {"numero_cni": None, "sexe": None, "date_expiration": dt.date(2020, 1, 1)}
    mrz = _mrz(date_expiration=dt.date(2027, 2, 17), date_expiration_valide=True)

    warnings = cross_validate(recto, {}, mrz)

    assert recto["date_expiration"] == dt.date(2027, 2, 17)
    assert any("MRZ retenu" in w for w in warnings)


def test_nin_completed_from_mrz_optional_field_when_missing():
    verso = {"nin": None}
    mrz = _mrz(optionnel1="1769199800087")

    cross_validate({"numero_cni": None, "sexe": None, "date_expiration": None}, verso, mrz)

    assert verso["nin"] == "1769199800087"
