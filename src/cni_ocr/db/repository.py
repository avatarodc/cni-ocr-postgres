"""Accès aux données cni_recto/cni_verso — upsert idempotent par numero_cni.

Le pipeline peut être rejoué plusieurs fois sur la même carte (tests, démo) sans
provoquer d'erreur de doublon: on utilise INSERT ... ON CONFLICT DO UPDATE plutôt
qu'un simple INSERT, pour que rejouer l'extraction d'une même CNI mette à jour
la ligne existante au lieu d'échouer.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cni_ocr.db.models import CniRecto, CniVerso


def upsert_recto(session: Session, data: dict) -> CniRecto:
    stmt = insert(CniRecto).values(**data)
    update_cols = {c: stmt.excluded[c] for c in data if c != "numero_cni"}
    stmt = stmt.on_conflict_do_update(index_elements=["numero_cni"], set_=update_cols)
    session.execute(stmt)
    return session.scalars(
        select(CniRecto).where(CniRecto.numero_cni == data["numero_cni"])
    ).one()


def upsert_verso(session: Session, data: dict) -> CniVerso:
    stmt = insert(CniVerso).values(**data)
    update_cols = {c: stmt.excluded[c] for c in data if c != "numero_cni"}
    stmt = stmt.on_conflict_do_update(index_elements=["numero_cni"], set_=update_cols)
    session.execute(stmt)
    return session.scalars(
        select(CniVerso).where(CniVerso.numero_cni == data["numero_cni"])
    ).one()


def get_by_numero_cni(session: Session, numero_cni: str) -> CniRecto | None:
    return session.scalars(
        select(CniRecto).where(CniRecto.numero_cni == numero_cni)
    ).one_or_none()


def list_recto(session: Session, offset: int = 0, limit: int = 20) -> list[CniRecto]:
    return list(
        session.scalars(select(CniRecto).order_by(CniRecto.id).offset(offset).limit(limit))
    )
