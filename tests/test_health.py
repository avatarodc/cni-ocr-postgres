"""Tests de /health — robustesse de la détection de connectivité DB."""
from __future__ import annotations

import pytest

from api.main import _database_is_reachable
from cni_ocr.db import session as db_session


def test_database_is_reachable_returns_false_on_sqlalchemy_error(monkeypatch):
    def _raise(*args, **kwargs):
        from sqlalchemy.exc import OperationalError

        raise OperationalError("SELECT 1", {}, Exception("connexion refusée"))

    monkeypatch.setattr(db_session.engine, "connect", _raise)
    assert _database_is_reachable() is False


def test_database_is_reachable_returns_false_on_unicode_decode_error(monkeypatch):
    # Reproduit un bug réel observé en production : psycopg2 échoue à décoder
    # en UTF-8 un message d'erreur serveur localisé (accents, ex. "mot de passe
    # incorrect") renvoyé avant la négociation de l'encodage client. Cette
    # UnicodeDecodeError n'est pas une SQLAlchemyError, donc sans ce cas géré
    # explicitement, /health plantait (500) au lieu de renvoyer "degraded".
    def _raise(*args, **kwargs):
        raise UnicodeDecodeError("utf-8", b"\xe9", 0, 1, "invalid continuation byte")

    monkeypatch.setattr(db_session.engine, "connect", _raise)
    assert _database_is_reachable() is False
