"""Modèles Pydantic exposés par l'API — distincts des modèles SQLAlchemy pour
ne pas coupler le contrat HTTP au schéma de table (ex: ajout de `warnings`,
champs MRZ bruts en plus des champs parsés)."""
from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field, field_validator

from cni_ocr.structuring.validators import NUMERO_CNI_RE, SEXE_VALIDES

# Plage de taille plausible (en mètres), alignée sur parse_taille (validators.py).
_TAILLE_MIN, _TAILLE_MAX = 0.5, 2.5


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


class CniDetailOut(BaseModel):
    """Fiche complète d'une carte persistée : recto + verso."""

    recto: CniRectoOut
    verso: CniVersoOut


class HealthResponse(BaseModel):
    status: str
    database: bool
    tesseract: bool


class RegionCount(BaseModel):
    region: str
    count: int


class StatsResponse(BaseModel):
    total_cartes: int
    cartes_aujourd_hui: int
    repartition_par_region: list[RegionCount]


class CniRectoUpdate(BaseModel):
    """Champs recto modifiables manuellement (tous optionnels).

    `numero_cni` n'y figure pas : il identifie la carte (clé d'upsert + clé
    étrangère du verso), il reste porté par l'URL et n'est pas modifiable ici.
    Les validations métier reprennent celles de l'extraction (validators.py) :
    sexe M/F, taille dans une plage plausible. Les dates sont typées `date`,
    Pydantic rejette (422) tout ce qui n'est pas un ISO `YYYY-MM-DD` valide.
    """

    model_config = ConfigDict(extra="forbid")

    prenom: str | None = None
    nom: str | None = None
    sexe: str | None = None
    taille: float | None = None
    lieu_naissance: str | None = None
    date_delivrance: dt.date | None = None
    date_expiration: dt.date | None = None
    centre_enregistrement: str | None = None
    adresse_domicile: str | None = None

    @field_validator("sexe")
    @classmethod
    def _validate_sexe(cls, value: str | None) -> str | None:
        if value is None:
            return None
        candidate = value.strip().upper()
        if candidate not in SEXE_VALIDES:
            raise ValueError("sexe doit valoir 'M' ou 'F'")
        return candidate

    @field_validator("taille")
    @classmethod
    def _validate_taille(cls, value: float | None) -> float | None:
        if value is None:
            return None
        if not (_TAILLE_MIN <= value <= _TAILLE_MAX):
            raise ValueError(f"taille hors plage plausible ({_TAILLE_MIN} à {_TAILLE_MAX} m)")
        return value


class CniVersoUpdate(BaseModel):
    """Champs verso modifiables manuellement (tous optionnels, texte libre)."""

    model_config = ConfigDict(extra="forbid")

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


class CniUpdateIn(BaseModel):
    """Corps du PATCH /cni/{numero_cni} : correction partielle recto et/ou verso."""

    model_config = ConfigDict(extra="forbid")

    recto: CniRectoUpdate | None = None
    verso: CniVersoUpdate | None = None


class CniRectoIn(CniRectoUpdate):
    """Recto complet pour la création/enregistrement (`numero_cni` requis)."""

    numero_cni: str

    @field_validator("numero_cni")
    @classmethod
    def _validate_numero_cni(cls, value: str) -> str:
        if not NUMERO_CNI_RE.match(value):
            raise ValueError("numero_cni doit être numérique (10 à 20 chiffres)")
        return value


class CniCreateIn(BaseModel):
    """Corps du POST /cni : enregistre une carte extraite (après vérification).

    Reprend les validations métier de l'extraction ; `verso` réutilise le même
    schéma que la mise à jour (tous champs optionnels, y compris les lignes MRZ).
    """

    model_config = ConfigDict(extra="forbid")

    recto: CniRectoIn
    verso: CniVersoUpdate = Field(default_factory=CniVersoUpdate)
