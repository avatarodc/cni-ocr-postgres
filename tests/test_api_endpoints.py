"""Tests des endpoints API ajoutés pour le frontend (detail, patch, stats, search).

Ces tests touchent la vraie base PostgreSQL (le repository utilise des
fonctionnalités spécifiques Postgres : ON CONFLICT, cast ::date). Ils sont
auto-skippés si la base n'est pas joignable, pour ne pas casser un CI sans DB.

Chaque test qui écrit s'appuie sur la fixture `seeded_card`, qui insère une
carte de test au numéro dédié `TEST_NUMERO` puis la supprime à la fin — sans
jamais toucher aux données réelles.
"""
from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from api.main import app
from cni_ocr.db.repository import upsert_recto, upsert_verso
from cni_ocr.db.session import engine, get_session

TEST_NUMERO = "99999999999999999"  # hors plage des vrais numéros, réservé aux tests


def _database_reachable() -> bool:
    try:
        from sqlalchemy.exc import SQLAlchemyError

        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:  # pragma: no cover - dépend de l'environnement
        return False


pytestmark = pytest.mark.skipif(
    not _database_reachable(), reason="Base PostgreSQL non joignable dans cet environnement"
)


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _delete_test_card() -> None:
    with engine.begin() as connection:
        # Verso d'abord (clé étrangère vers recto).
        connection.execute(text("DELETE FROM cni_verso WHERE numero_cni = :n"), {"n": TEST_NUMERO})
        connection.execute(text("DELETE FROM cni_recto WHERE numero_cni = :n"), {"n": TEST_NUMERO})


@pytest.fixture()
def seeded_card():
    """Insère une carte de test complète et la nettoie en fin de test."""
    _delete_test_card()
    with get_session() as session:
        upsert_recto(
            session,
            {
                "numero_cni": TEST_NUMERO,
                "prenom": "TEST",
                "nom": "DIOP",
                "sexe": "M",
                "taille": 1.80,
                "date_expiration": dt.date(2030, 1, 1),
            },
        )
        upsert_verso(
            session,
            {
                "numero_cni": TEST_NUMERO,
                "code_pays": "SEN",
                "region": "DAKAR",
                "mrz_ligne1": "I<SEN9999999999<<<<<<<<<<<<<<<",
            },
        )
    yield TEST_NUMERO
    _delete_test_card()


# --- POST /cni (enregistrement après vérification) -----------------------


def test_create_cni_persists_and_returns_detail(client):
    _delete_test_card()
    try:
        response = client.post(
            "/cni",
            json={
                "recto": {"numero_cni": TEST_NUMERO, "prenom": "AWA", "nom": "BA", "sexe": "F"},
                "verso": {"code_pays": "SEN", "region": "THIES"},
            },
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["recto"]["prenom"] == "AWA"
        assert body["verso"]["region"] == "THIES"
        # Réellement persistée : relisible via /detail
        assert client.get(f"/cni/{TEST_NUMERO}/detail").status_code == 200
    finally:
        _delete_test_card()


def test_create_cni_requires_numeric_numero(client):
    response = client.post("/cni", json={"recto": {"numero_cni": "ABC"}, "verso": {}})
    assert response.status_code == 422


def test_create_cni_upserts_existing(client, seeded_card):
    # Réenregistrer un numéro existant met à jour (upsert), ne duplique pas.
    response = client.post(
        "/cni",
        json={"recto": {"numero_cni": seeded_card, "prenom": "NOUVEAU"}, "verso": {"region": "FATICK"}},
    )
    assert response.status_code == 200
    assert response.json()["recto"]["prenom"] == "NOUVEAU"
    assert response.json()["verso"]["region"] == "FATICK"


# --- GET /cni/{numero}/detail (1.2) --------------------------------------


def test_detail_returns_recto_and_verso(client, seeded_card):
    response = client.get(f"/cni/{seeded_card}/detail")
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {"recto", "verso"}
    assert body["recto"]["numero_cni"] == seeded_card
    assert body["recto"]["prenom"] == "TEST"
    assert body["verso"]["code_pays"] == "SEN"
    assert body["verso"]["region"] == "DAKAR"


def test_detail_unknown_returns_404(client):
    response = client.get("/cni/00000000000000000/detail")
    assert response.status_code == 404
    assert "detail" in response.json()


# --- PATCH /cni/{numero} (1.3) -------------------------------------------


def test_patch_updates_recto_and_verso(client, seeded_card):
    response = client.patch(
        f"/cni/{seeded_card}",
        json={"recto": {"prenom": "MODIFIE", "sexe": "f"}, "verso": {"commune": "MBAO"}},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["recto"]["prenom"] == "MODIFIE"
    assert body["recto"]["sexe"] == "F"  # normalisé
    assert body["recto"]["nom"] == "DIOP"  # champ non transmis inchangé
    assert body["verso"]["commune"] == "MBAO"
    assert body["verso"]["region"] == "DAKAR"  # champ non transmis inchangé


def test_patch_unknown_returns_404(client):
    response = client.patch("/cni/00000000000000000", json={"recto": {"nom": "X"}})
    assert response.status_code == 404


def test_patch_invalid_sexe_returns_422(client, seeded_card):
    response = client.patch(f"/cni/{seeded_card}", json={"recto": {"sexe": "X"}})
    assert response.status_code == 422


def test_patch_unknown_field_returns_422(client, seeded_card):
    # numero_cni n'est pas modifiable (extra="forbid").
    response = client.patch(f"/cni/{seeded_card}", json={"recto": {"numero_cni": "123"}})
    assert response.status_code == 422


def test_patch_can_clear_field_with_null(client, seeded_card):
    response = client.patch(f"/cni/{seeded_card}", json={"recto": {"lieu_naissance": None}})
    assert response.status_code == 200
    assert response.json()["recto"]["lieu_naissance"] is None


# --- GET /stats (1.4) ----------------------------------------------------


def test_stats_shape_and_counts(client, seeded_card):
    response = client.get("/stats")
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {"total_cartes", "cartes_aujourd_hui", "repartition_par_region"}
    assert isinstance(body["total_cartes"], int)
    assert body["total_cartes"] >= 1
    assert isinstance(body["repartition_par_region"], list)
    # La carte de test (région DAKAR) doit apparaître dans la répartition.
    regions = {r["region"] for r in body["repartition_par_region"]}
    assert "DAKAR" in regions
    for entry in body["repartition_par_region"]:
        assert set(entry.keys()) == {"region", "count"}


# --- GET /cni : search + X-Total-Count (1.5) -----------------------------


def test_list_exposes_total_count_header(client, seeded_card):
    response = client.get("/cni?limit=5")
    assert response.status_code == 200
    assert "X-Total-Count" in response.headers
    assert int(response.headers["X-Total-Count"]) >= 1
    assert isinstance(response.json(), list)


def test_search_filters_case_insensitively(client, seeded_card):
    response = client.get("/cni?search=diop")  # nom = DIOP, recherche en minuscules
    assert response.status_code == 200
    numeros = {c["numero_cni"] for c in response.json()}
    assert seeded_card in numeros


def test_search_no_match_returns_empty(client, seeded_card):
    response = client.get("/cni?search=zzz_inexistant_zzz")
    assert response.status_code == 200
    assert response.json() == []
    assert response.headers["X-Total-Count"] == "0"
