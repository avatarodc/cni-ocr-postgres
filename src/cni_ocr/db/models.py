"""Modèles SQLAlchemy miroir du schéma défini dans db/ddl.sql."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import CHAR, TEXT, Date, ForeignKey, Numeric, String, TIMESTAMP, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class CniRecto(Base):
    __tablename__ = "cni_recto"

    id: Mapped[int] = mapped_column(primary_key=True)
    numero_cni: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    prenom: Mapped[str | None] = mapped_column(String(100))
    nom: Mapped[str | None] = mapped_column(String(100))
    sexe: Mapped[str | None] = mapped_column(CHAR(1))
    taille: Mapped[float | None] = mapped_column(Numeric(3, 2))
    lieu_naissance: Mapped[str | None] = mapped_column(String(150))
    date_delivrance: Mapped[dt.date | None] = mapped_column(Date)
    date_expiration: Mapped[dt.date | None] = mapped_column(Date)
    centre_enregistrement: Mapped[str | None] = mapped_column(String(150))
    adresse_domicile: Mapped[str | None] = mapped_column(TEXT)
    # Additive, absente de l'énoncé : nécessaire aux statistiques du frontend
    # (cartes ajoutées aujourd'hui). Jamais fournie par le pipeline OCR — la
    # valeur par défaut PostgreSQL s'applique à l'insertion, et upsert_recto()
    # ne la touche jamais lors d'une mise à jour (absente du dict `data`).
    date_creation: Mapped[dt.datetime] = mapped_column(TIMESTAMP, server_default=func.current_timestamp())

    verso: Mapped["CniVerso | None"] = relationship(back_populates="recto", uselist=False)


class CniVerso(Base):
    __tablename__ = "cni_verso"

    id: Mapped[int] = mapped_column(primary_key=True)
    numero_cni: Mapped[str] = mapped_column(
        String(20), ForeignKey("cni_recto.numero_cni"), unique=True, nullable=False
    )
    code_pays: Mapped[str | None] = mapped_column(CHAR(3))
    numero_electeur: Mapped[str | None] = mapped_column(String(30))
    region: Mapped[str | None] = mapped_column(String(100))
    departement: Mapped[str | None] = mapped_column(String(100))
    arrondissement: Mapped[str | None] = mapped_column(String(100))
    commune: Mapped[str | None] = mapped_column(String(100))
    lieu_vote: Mapped[str | None] = mapped_column(String(150))
    bureau: Mapped[str | None] = mapped_column(String(150))
    nin: Mapped[str | None] = mapped_column(String(20))
    mrz_ligne1: Mapped[str | None] = mapped_column(String(44))
    mrz_ligne2: Mapped[str | None] = mapped_column(String(44))
    mrz_ligne3: Mapped[str | None] = mapped_column(String(44))

    recto: Mapped["CniRecto"] = relationship(back_populates="verso")
