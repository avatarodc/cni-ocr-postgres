"""Test d'intégration du pipeline complet sur l'échantillon réel disponible.

L'image (data/samples/recto|verso/sample01_*) est une vraie pièce d'identité
et n'est jamais commitée (voir .gitignore) : ce test ne s'exécute donc que
localement, sur la machine où l'échantillon a été déposé. Les assertions
vérifient le FORMAT attendu de chaque champ plutôt que sa valeur littérale,
pour ne jamais faire dépendre le dépôt public de données personnelles
réelles — la vérification d'exactitude complète (valeur par valeur) se fait
localement via scripts/run_batch_test.py + data/samples/ground_truth.csv
(non commité, contient des données personnelles réelles).
"""
from __future__ import annotations

import datetime as dt
import re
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


def test_recto_fields_have_expected_format(result):
    recto = result["recto"]
    assert re.fullmatch(r"\d{10,20}", recto["numero_cni"])
    assert recto["prenom"] and recto["prenom"].isupper()
    assert recto["nom"] and recto["nom"].isupper()
    assert recto["sexe"] in ("M", "F")
    assert 0.5 <= recto["taille"] <= 2.5
    assert recto["lieu_naissance"] and recto["lieu_naissance"].isupper()
    assert isinstance(recto["date_delivrance"], dt.date)
    assert isinstance(recto["date_expiration"], dt.date)
    assert recto["date_expiration"] > recto["date_delivrance"]
    assert recto["centre_enregistrement"]
    assert recto["adresse_domicile"]


def test_verso_fields_have_expected_format(result):
    verso = result["verso"]
    assert verso["code_pays"] == "SEN"
    assert re.fullmatch(r"\d+", verso["numero_electeur"])
    assert verso["region"] and verso["region"].isupper()
    assert verso["departement"] and verso["departement"].isupper()
    assert verso["arrondissement"] and verso["arrondissement"].isupper()
    assert verso["commune"] and verso["commune"].isupper()
    assert verso["lieu_vote"]
    assert re.fullmatch(r"\d+", verso["bureau"])
    assert re.fullmatch(r"[\d ]+", verso["nin"])
    assert verso["numero_cni"] == result["recto"]["numero_cni"]


def test_mrz_lines_have_expected_td1_format(result):
    # 30 caractères, alphabet MRZ strict (A-Z/0-9/'<') pour chaque ligne —
    # verrouille la localisation dynamique de la bande MRZ et la
    # reconnaissance Tesseract sans dépendre du contenu réel de la carte.
    verso = result["verso"]
    mrz_line_re = re.compile(r"[A-Z0-9<]{28,32}")
    assert mrz_line_re.fullmatch(verso["mrz_ligne1"])
    assert mrz_line_re.fullmatch(verso["mrz_ligne2"])
    assert mrz_line_re.fullmatch(verso["mrz_ligne3"])
    assert "<<" in verso["mrz_ligne3"]  # séparateur nom/prénoms


def test_cross_validate_reports_no_warning_when_everything_agrees(result):
    # Sur cet échantillon, tous les checksums ICAO sont valides et l'OCR/la
    # MRZ s'accordent partout: aucun avertissement attendu.
    assert result["warnings"] == []
