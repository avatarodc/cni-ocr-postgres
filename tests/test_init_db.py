"""Tests de db/init_db.py — messages d'erreur actionnables sur échec de connexion."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "db"))
from init_db import apply_ddl  # noqa: E402


def test_apply_ddl_wraps_unicode_decode_error(monkeypatch):
    # Reproduit un bug réel observé en production : PostgreSQL refuse la
    # connexion (identifiants incorrects, base/rôle inexistants...) et renvoie
    # un message d'erreur localisé contenant des accents, dans un encodage
    # que psycopg2 tente à tort de décoder en UTF-8 avant même que le message
    # ne soit lisible — l'erreur brute ("invalid continuation byte") ne dit
    # rien sur la vraie cause (mauvais mot de passe, base absente...).
    class _FakeEngine:
        def begin(self):
            raise UnicodeDecodeError("utf-8", b"\xe9", 0, 1, "invalid continuation byte")

        def dispose(self):
            pass

    monkeypatch.setattr("init_db.create_engine", lambda *a, **k: _FakeEngine())
    with pytest.raises(RuntimeError, match="psql"):
        apply_ddl("postgresql+psycopg2://postgres@127.0.0.1:5432/cni_db")
