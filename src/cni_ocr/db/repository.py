"""Accès aux données cni_recto/cni_verso — upsert idempotent par numero_cni.

Le pipeline peut être rejoué plusieurs fois sur la même carte (tests, démo) sans
provoquer d'erreur de doublon: on utilise INSERT ... ON CONFLICT DO UPDATE plutôt
qu'un simple INSERT, pour que rejouer l'extraction d'une même CNI mette à jour
la ligne existante au lieu d'échouer.
"""
from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cni_ocr.db.models import Base, CniRecto, CniVerso


def _fit_to_columns(model: type[Base], data: dict) -> dict:
    """Tronque les valeurs texte dépassant la largeur de leur colonne.

    Filet de sécurité : un artefact OCR anormalement long (ex. un bout de
    bandeau titre capté à la place d'un champ court) ne doit jamais faire
    échouer l'INSERT avec StringDataRightTruncation (-> 500). On préfère
    stocker une valeur tronquée, corrigeable ensuite via PATCH, plutôt que de
    perdre toute l'extraction. Les validateurs métier restent la première
    ligne de défense (ils annulent les valeurs manifestement fausses).
    """
    columns = model.__table__.columns
    fitted = {}
    for key, value in data.items():
        if isinstance(value, str) and key in columns:
            length = getattr(columns[key].type, "length", None)
            if length is not None and len(value) > length:
                value = value[:length]
        fitted[key] = value
    return fitted


def upsert_recto(session: Session, data: dict) -> CniRecto:
    data = _fit_to_columns(CniRecto, data)
    stmt = insert(CniRecto).values(**data)
    update_cols = {c: stmt.excluded[c] for c in data if c != "numero_cni"}
    stmt = stmt.on_conflict_do_update(index_elements=["numero_cni"], set_=update_cols)
    session.execute(stmt)
    return session.scalars(
        select(CniRecto).where(CniRecto.numero_cni == data["numero_cni"])
    ).one()


def upsert_verso(session: Session, data: dict) -> CniVerso:
    data = _fit_to_columns(CniVerso, data)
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


def get_verso_by_numero_cni(session: Session, numero_cni: str) -> CniVerso | None:
    return session.scalars(
        select(CniVerso).where(CniVerso.numero_cni == numero_cni)
    ).one_or_none()


def _search_filter(search: str | None):
    """Construit le filtre ILIKE (insensible à la casse) sur numero_cni/nom/prenom.

    Renvoie None si aucune recherche, pour laisser la requête inchangée.
    """
    if not search or not search.strip():
        return None
    pattern = f"%{search.strip()}%"
    return or_(
        CniRecto.numero_cni.ilike(pattern),
        CniRecto.nom.ilike(pattern),
        CniRecto.prenom.ilike(pattern),
    )


def list_recto(
    session: Session, offset: int = 0, limit: int = 20, search: str | None = None
) -> list[CniRecto]:
    stmt = select(CniRecto)
    condition = _search_filter(search)
    if condition is not None:
        stmt = stmt.where(condition)
    stmt = stmt.order_by(CniRecto.id).offset(offset).limit(limit)
    return list(session.scalars(stmt))


def count_recto(session: Session, search: str | None = None) -> int:
    """Total de cartes correspondant à `search` (indépendant de la pagination)."""
    stmt = select(func.count()).select_from(CniRecto)
    condition = _search_filter(search)
    if condition is not None:
        stmt = stmt.where(condition)
    return int(session.scalar(stmt) or 0)


def update_recto_fields(session: Session, numero_cni: str, fields: dict) -> CniRecto | None:
    """Applique une mise à jour partielle au recto. None si la carte n'existe pas.

    `fields` ne contient que les champs à modifier (déjà validés en amont).
    """
    recto = get_by_numero_cni(session, numero_cni)
    if recto is None:
        return None
    for key, value in fields.items():
        setattr(recto, key, value)
    session.flush()
    return recto


def update_verso_fields(session: Session, numero_cni: str, fields: dict) -> CniVerso:
    """Applique une mise à jour partielle au verso, en le créant s'il n'existe pas.

    Le verso peut manquer si l'extraction n'a persisté qu'un recto (cas
    théorique) ; on l'upsert alors pour ne pas perdre la correction manuelle.
    """
    verso = get_verso_by_numero_cni(session, numero_cni)
    if verso is None:
        verso = CniVerso(numero_cni=numero_cni, **fields)
        session.add(verso)
    else:
        for key, value in fields.items():
            setattr(verso, key, value)
    session.flush()
    return verso


def get_stats(session: Session) -> dict:
    """Statistiques dashboard : total, créées aujourd'hui, répartition par région."""
    total_cartes = int(session.scalar(select(func.count()).select_from(CniRecto)) or 0)

    cartes_aujourd_hui = int(
        session.scalar(
            select(func.count())
            .select_from(CniRecto)
            .where(func.date(CniRecto.created_at) == func.current_date())
        )
        or 0
    )

    region_rows = session.execute(
        select(CniVerso.region, func.count())
        .where(CniVerso.region.isnot(None))
        .group_by(CniVerso.region)
        .order_by(func.count().desc())
    ).all()
    repartition_par_region = [
        {"region": region, "count": int(count)} for region, count in region_rows
    ]

    return {
        "total_cartes": total_cartes,
        "cartes_aujourd_hui": cartes_aujourd_hui,
        "repartition_par_region": repartition_par_region,
    }
