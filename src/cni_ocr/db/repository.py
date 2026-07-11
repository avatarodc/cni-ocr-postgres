"""Accès aux données cni_recto/cni_verso — upsert idempotent par numero_cni.

Le pipeline peut être rejoué plusieurs fois sur la même carte (tests, démo) sans
provoquer d'erreur de doublon: on utilise INSERT ... ON CONFLICT DO UPDATE plutôt
qu'un simple INSERT, pour que rejouer l'extraction d'une même CNI mette à jour
la ligne existante au lieu d'échouer.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import func, or_, select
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


def _search_filter(search: str | None):
    """Filtre `ILIKE` sur numero_cni/prenom/nom — insensible à la casse,
    correspond à une recherche libre côté frontend (barre de recherche)."""
    if not search or not search.strip():
        return None
    pattern = f"%{search.strip()}%"
    return or_(
        CniRecto.numero_cni.ilike(pattern),
        CniRecto.prenom.ilike(pattern),
        CniRecto.nom.ilike(pattern),
    )


def list_recto(
    session: Session, offset: int = 0, limit: int = 20, search: str | None = None
) -> list[CniRecto]:
    stmt = select(CniRecto).order_by(CniRecto.id)
    condition = _search_filter(search)
    if condition is not None:
        stmt = stmt.where(condition)
    return list(session.scalars(stmt.offset(offset).limit(limit)))


def count_recto(session: Session, search: str | None = None) -> int:
    """Total de cartes correspondant au filtre — sert à l'en-tête X-Total-Count
    de GET /cni pour une pagination correcte côté frontend."""
    stmt = select(func.count()).select_from(CniRecto)
    condition = _search_filter(search)
    if condition is not None:
        stmt = stmt.where(condition)
    return session.scalar(stmt) or 0


def update_recto_partial(session: Session, numero_cni: str, updates: dict) -> CniRecto | None:
    """Met à jour uniquement les champs fournis (`updates`) — jamais `numero_cni`
    (identité de la carte, non modifiable). Renvoie None si la carte n'existe pas."""
    recto = get_by_numero_cni(session, numero_cni)
    if recto is None:
        return None
    for field, value in updates.items():
        if field != "numero_cni":
            setattr(recto, field, value)
    session.flush()
    return recto


def update_verso_partial(session: Session, numero_cni: str, updates: dict) -> CniVerso | None:
    verso = session.scalars(select(CniVerso).where(CniVerso.numero_cni == numero_cni)).one_or_none()
    if verso is None:
        return None
    for field, value in updates.items():
        if field != "numero_cni":
            setattr(verso, field, value)
    session.flush()
    return verso


def get_stats(session: Session) -> dict:
    """Statistiques du tableau de bord : total de cartes, cartes ajoutées
    aujourd'hui (`date_creation`), répartition par région (verso, hors valeurs
    manquantes — carte non inscrite au fichier électoral par exemple)."""
    total = session.scalar(select(func.count()).select_from(CniRecto)) or 0

    today = dt.date.today()
    today_count = (
        session.scalar(
            select(func.count())
            .select_from(CniRecto)
            .where(func.date(CniRecto.date_creation) == today)
        )
        or 0
    )

    region_rows = session.execute(
        select(CniVerso.region, func.count())
        .where(CniVerso.region.is_not(None))
        .group_by(CniVerso.region)
        .order_by(func.count().desc())
    ).all()

    return {
        "total_cartes": total,
        "cartes_aujourd_hui": today_count,
        "repartition_par_region": [{"region": region, "count": count} for region, count in region_rows],
    }
