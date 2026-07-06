"""Applique le script DDL (db/ddl.sql) sur la base configurée par DATABASE_URL.

Usage:
    python db/init_db.py
"""
from __future__ import annotations

import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

DDL_PATH = Path(__file__).parent / "ddl.sql"


def get_database_url() -> str:
    import os

    load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "DATABASE_URL manquant. Copiez .env.example en .env et renseignez "
            "les identifiants PostgreSQL avant de lancer ce script."
        )
    return url


def apply_ddl(database_url: str) -> None:
    ddl_sql = DDL_PATH.read_text(encoding="utf-8")
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            connection.execute(text(ddl_sql))
    except OperationalError as exc:
        raise RuntimeError(
            f"Impossible de se connecter à la base ({database_url.split('@')[-1]}). "
            "Vérifiez que PostgreSQL est démarré et que la base existe "
            "(CREATE DATABASE cni_db;)."
        ) from exc
    finally:
        engine.dispose()


def main() -> int:
    try:
        database_url = get_database_url()
        apply_ddl(database_url)
    except RuntimeError as exc:
        print(f"Erreur: {exc}", file=sys.stderr)
        return 1

    print("Tables cni_recto et cni_verso créées (ou déjà présentes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
