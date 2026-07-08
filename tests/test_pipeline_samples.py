"""Test d'intégration du pipeline complet sur l'échantillon réel disponible.

Depuis le passage à EasyOCR (détection de texte + appariement label -> valeur,
cf. ocr/recto.py), tous les champs texte de sample01 sont exacts à 100% —
verrouillé ici pour détecter toute régression future du pipeline ou du
matching label -> valeur (cf. scripts/run_batch_test.py pour la mesure
multi-échantillons, moins parfaite sur des photos de moindre qualité).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from cni_ocr.pipeline import process_cni

SAMPLES_DIR = Path(__file__).resolve().parents[1] / "data" / "samples"
RECTO_PATH = SAMPLES_DIR / "recto" / "sample01_recto.jpeg"
VERSO_PATH = SAMPLES_DIR / "verso" / "sample01_verso.jpeg"

pytestmark = pytest.mark.skipif(
    not (RECTO_PATH.exists() and VERSO_PATH.exists()),
    reason="Échantillon réel data/samples/sample01_* absent de cet environnement",
)


@pytest.fixture(scope="module")
def result() -> dict[str, object]:
    return process_cni(str(RECTO_PATH), str(VERSO_PATH))


def test_recto_fields_are_exact(result):
    recto = result["recto"]
    assert recto["numero_cni"] == "10119980302000037"
    assert recto["prenom"] == "MAMADOU"
    assert recto["nom"] == "GUEYE"
    assert recto["sexe"] == "M"
    assert recto["taille"] == 1.85
    assert recto["lieu_naissance"] == "MBAO"
    assert str(recto["date_delivrance"]) == "2017-02-18"
    assert str(recto["date_expiration"]) == "2027-02-17"
    assert recto["centre_enregistrement"] == "COMMISSARIAT DU POINT E"
    assert recto["adresse_domicile"] == "KEUR MBAYE FALL"


def test_verso_fields_are_exact(result):
    verso = result["verso"]
    assert verso["code_pays"] == "SEN"
    assert verso["numero_electeur"] == "102529882"
    assert verso["region"] == "DAKAR"
    assert verso["departement"] == "PIKINE"
    assert verso["arrondissement"] == "THIAROYE"
    assert verso["commune"] == "MBAO"
    assert verso["lieu_vote"] == "ECOLE KEUR MBAYE FALL"
    assert verso["bureau"] == "16"
    assert verso["nin"] == "1 769 1998 00087"
    assert verso["numero_cni"] == "10119980302000037"


def test_mrz_lines_are_exact(result):
    # Depuis la localisation dynamique de la bande MRZ (ocr.verso._locate_mrz_band,
    # qui remplace une zone relative fixe), les 3 lignes sont désormais exactes
    # sur cet échantillon — verrouillé pour détecter toute régression sur la
    # localisation ou la reconnaissance Tesseract de la MRZ.
    verso = result["verso"]
    assert verso["mrz_ligne1"] == "I<SEN101199803<020000378<<<<<<"
    assert verso["mrz_ligne2"] == "9803020M2702179SEN<<<<<<<<<<<2"
    assert verso["mrz_ligne3"] == "GUEYE<<MAMADOU<<<<<<<<<<<<<<<<"


def test_cross_validate_reports_no_warning_when_everything_agrees(result):
    # Les 3 lignes MRZ étant désormais exactes, tous les checksums ICAO sont
    # valides et l'OCR/la MRZ s'accordent partout: aucun avertissement attendu.
    assert result["warnings"] == []
