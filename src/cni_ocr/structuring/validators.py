"""Validation et nettoyage des champs extraits par OCR (recto/verso).

Chaque fonction est tolérante aux erreurs de reconnaissance OCR courantes
(espaces parasites, confusions O/0, séparateurs de date variables) mais ne
masque jamais un échec : une valeur non validable renvoie `None` plutôt
qu'une valeur devinée, pour que l'appelant puisse la signaler (`warnings`).
"""
from __future__ import annotations

import datetime as dt
import re

NUMERO_CNI_RE = re.compile(r"^\d{10,20}$")  # VARCHAR(20) en base ; carte CEDEAO réelle = 17 chiffres
SEXE_VALIDES = {"M", "F"}
CODE_PAYS_RE = re.compile(r"^[A-Z]{3}$")  # ISO 3166-1 alpha-3 (ex. "SEN"), colonne CHAR(3)

_DATE_SEPARATORS_RE = re.compile(r"[.\-\s]")
_DATE_RE = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")


def clean_text(raw: str | None) -> str | None:
    """Trim et normalise les espaces multiples; renvoie None si vide."""
    if raw is None:
        return None
    cleaned = re.sub(r"\s+", " ", raw).strip()
    return cleaned or None


def clean_numero_cni(raw: str | None) -> str | None:
    """Nettoie puis valide le numéro de CNI (chiffres uniquement, 10-15 car.)."""
    if raw is None:
        return None
    candidate = re.sub(r"[^0-9OoIl]", "", raw)
    candidate = candidate.translate(str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1"}))
    return candidate if NUMERO_CNI_RE.match(candidate) else None


def clean_code_pays(raw: str | None) -> str | None:
    """Valide le code pays (3 lettres, ex. 'SEN'); None sinon.

    L'OCR du verso confond parfois le label 'Code pays' avec un morceau du
    bandeau titre (ex. 'INFORMATIONS ELECTORALES') : on ne garde que les
    lettres et on n'accepte la valeur que si elle fait exactement 3 lettres
    (jamais de valeur devinée). Évite aussi l'insertion d'une chaîne trop
    longue dans la colonne CHAR(3) (qui provoquait une erreur SQL).
    """
    if raw is None:
        return None
    candidate = re.sub(r"[^A-Za-z]", "", raw).upper()
    return candidate if CODE_PAYS_RE.match(candidate) else None


def clean_sexe(raw: str | None) -> str | None:
    """Normalise en 'M'/'F'; None si non reconnu (jamais de valeur devinée)."""
    if raw is None:
        return None
    candidate = raw.strip().upper()
    return candidate if candidate in SEXE_VALIDES else None


def parse_date_fr(raw: str | None) -> dt.date | None:
    """Convertit une date JJ/MM/AAAA (OCR) en `date`; None si invalide.

    Corrige les confusions OCR fréquentes (séparateurs '.'/'-'/espace -> '/',
    'O' -> '0') avant de valider le format.
    """
    if raw is None:
        return None
    candidate = raw.strip().translate(str.maketrans({"O": "0", "o": "0"}))
    candidate = _DATE_SEPARATORS_RE.sub("/", candidate)
    match = _DATE_RE.match(candidate)
    if not match:
        return None
    day, month, year = (int(part) for part in match.groups())
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


_TAILLE_CM_RE = re.compile(r"^(\d{2,3})\s*cm$")
_TAILLE_M_RE = re.compile(r"^(\d)[.,](\d{1,2})$")


def parse_taille(raw: str | None) -> float | None:
    """Convertit une taille OCR en mètres (NUMERIC(3,2) -> 2 décimales).

    Gère les deux formats rencontrés sur les CNI sénégalaises : centimètres
    explicites ('185cm', '185 cm') et mètres à virgule ('1,85'). Une valeur
    en centimètres est divisée par 100 avant validation de plage.
    """
    if raw is None:
        return None
    candidate = raw.strip().lower().replace(" ", "")

    match_cm = _TAILLE_CM_RE.match(candidate)
    if match_cm:
        value = int(match_cm.group(1)) / 100
        return value if 0.5 <= value <= 2.5 else None

    match_m = _TAILLE_M_RE.match(candidate.replace(",", "."))
    if match_m:
        value = float(f"{match_m.group(1)}.{match_m.group(2)}")
        return value if 0.5 <= value <= 2.5 else None

    return None
