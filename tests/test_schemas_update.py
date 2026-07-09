"""Tests des validations métier du schéma CniUpdateIn (sans base de données)."""
from __future__ import annotations

import datetime as dt

import pytest
from pydantic import ValidationError

from cni_ocr.schemas import CniUpdateIn


def test_sexe_is_normalized_uppercase():
    assert CniUpdateIn(recto={"sexe": "m"}).recto.sexe == "M"
    assert CniUpdateIn(recto={"sexe": "F"}).recto.sexe == "F"


def test_sexe_invalid_is_rejected():
    with pytest.raises(ValidationError):
        CniUpdateIn(recto={"sexe": "X"})


def test_date_accepts_iso_and_rejects_fr_format():
    assert CniUpdateIn(recto={"date_expiration": "2027-02-17"}).recto.date_expiration == dt.date(
        2027, 2, 17
    )
    with pytest.raises(ValidationError):
        CniUpdateIn(recto={"date_expiration": "17/02/2027"})


def test_taille_out_of_range_is_rejected():
    assert CniUpdateIn(recto={"taille": 1.85}).recto.taille == 1.85
    with pytest.raises(ValidationError):
        CniUpdateIn(recto={"taille": 9.9})


def test_numero_cni_is_not_modifiable():
    # numero_cni identifie la carte : exclu du schéma (extra="forbid").
    with pytest.raises(ValidationError):
        CniUpdateIn(recto={"numero_cni": "123"})


def test_exclude_unset_distinguishes_absent_from_null():
    assert CniUpdateIn(recto={"nom": None}).recto.model_dump(exclude_unset=True) == {"nom": None}
    assert CniUpdateIn(recto={}).recto.model_dump(exclude_unset=True) == {}
