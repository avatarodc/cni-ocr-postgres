"""Modèles Pydantic exposés par l'API — distincts des modèles SQLAlchemy pour
ne pas coupler le contrat HTTP au schéma de table (ex: ajout de `warnings`,
champs MRZ bruts en plus des champs parsés)."""
from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict


class CniRectoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    numero_cni: str
    prenom: str | None = None
    nom: str | None = None
    sexe: str | None = None
    taille: float | None = None
    lieu_naissance: str | None = None
    date_delivrance: dt.date | None = None
    date_expiration: dt.date | None = None
    centre_enregistrement: str | None = None
    adresse_domicile: str | None = None


class CniVersoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code_pays: str | None = None
    numero_electeur: str | None = None
    region: str | None = None
    departement: str | None = None
    arrondissement: str | None = None
    commune: str | None = None
    lieu_vote: str | None = None
    bureau: str | None = None
    nin: str | None = None
    mrz_ligne1: str | None = None
    mrz_ligne2: str | None = None
    mrz_ligne3: str | None = None


class CniExtractionResponse(BaseModel):
    recto: CniRectoOut
    verso: CniVersoOut
    warnings: list[str] = []
    persisted: bool


class HealthResponse(BaseModel):
    status: str
    database: bool
    tesseract: bool
