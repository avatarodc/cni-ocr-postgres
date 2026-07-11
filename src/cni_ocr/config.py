"""Configuration centrale du pipeline: chemins Tesseract, connexion DB, mots-clés
de labels pour l'extraction recto/verso.

L'extraction des champs recto/verso ne repose plus sur des zones de crop
fixes (abandonnées : elles ne généralisaient pas à un cadrage photo différent,
cf. rapport) mais sur une détection de texte (EasyOCR) + recherche de labels
par mots-clés (RECTO_LABEL_KEYWORDS / VERSO_LABEL_KEYWORDS ci-dessous). Seule
la zone MRZ garde une notion de position, mais désormais localisée
dynamiquement (voir ocr.verso._locate_mrz_band) plutôt que fixée ici.

RelativeZone (coordonnées 0.0-1.0 par rapport à une image redimensionnée à
une largeur canonique) reste utilisé ponctuellement pour ce repli MRZ.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import NamedTuple

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _read_path_env(name: str, default: str) -> str:
    """Lit une variable d'environnement censée contenir un chemin de fichier,
    et détecte tôt une corruption connue : un antislash suivi de 't'/'n'/'r'
    dans un chemin Windows (ex. "...OCR\tesseract.exe") peut être interprété
    comme un caractère spécial (tabulation, retour à la ligne...) par certains
    lecteurs de .env, remplaçant silencieusement une partie du chemin par ce
    caractère — le programme échoue alors bien plus loin avec une erreur
    cryptique ("Tesseract not found") qui ne pointe jamais vers la vraie
    cause. Un caractère de contrôle dans un chemin n'étant jamais légitime,
    on lève ici une erreur explicite et actionnable dès le chargement de la
    config plutôt que de laisser planter le pipeline en profondeur.
    """
    value = os.environ.get(name, default)
    if any(c in value for c in ("\t", "\n", "\r")):
        raise ValueError(
            f"La variable d'environnement {name} contient un caractère de contrôle "
            f"(tabulation/retour à la ligne) — signe que le chemin a été corrompu dans "
            f"le fichier .env (ex. \"\\t\" interprété comme une tabulation au lieu d'un "
            f"antislash littéral). Corrige le fichier .env en utilisant des slashs (/) "
            f"plutôt que des antislashs (\\), ex: C:/Program Files/Tesseract-OCR/tesseract.exe"
        )
    return value


TESSERACT_CMD = _read_path_env("TESSERACT_CMD", r"C:\Program Files\Tesseract-OCR\tesseract.exe")
TESSDATA_PREFIX = _read_path_env("TESSDATA_PREFIX", str(PROJECT_ROOT / "tessdata"))

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg2://postgres@127.0.0.1:5432/cni_db")

CANONICAL_WIDTH = 1200


class RelativeZone(NamedTuple):
    """Rectangle exprimé en fractions (0.0-1.0) de la largeur/hauteur canonique."""

    x0: float
    y0: float
    x1: float
    y1: float


# Mots-clés de labels pour l'extraction par détection de texte (EasyOCR) +
# appariement label -> valeur (ocr.text_box) : pas de position fixe, le label
# est recherché n'importe où sur l'image puis sa valeur déduite par position
# relative (voir ocr.text_box.find_value_for_label). Chaque champ liste
# plusieurs variantes pour tolérer une reconnaissance partielle du label.
RECTO_LABEL_KEYWORDS: dict[str, list[str]] = {
    # "identite" seul matche aussi le bandeau titre "CARTE D'IDENTITE CEDEAO"
    # (rencontré avant le vrai label dans l'ordre de lecture) — "de la carte"
    # ne matche que "N° de la carte d'identité", plus spécifique.
    "numero_cni": ["de la carte"],
    "prenom": ["prenoms", "prenom"],
    "nom": ["nom"],
    "sexe": ["sexe"],
    "taille": ["taille"],
    "lieu_naissance": ["lieu de naissance"],
    "date_delivrance": ["date de delivrance", "delivrance"],
    "date_expiration": ["date d'expiration", "expiration"],
    "centre_enregistrement": ["centre d'enregistrement", "enregistrement"],
    "adresse_domicile": ["adresse du domicile", "domicile"],
}

# Labels physiquement présents sur la carte mais dont le champ n'est pas
# extrait (pas de colonne correspondante dans le DDL, ex. la date de
# naissance n'est stockée que dans la MRZ côté verso). Sans cette liste, le
# label "Date de naissance" — non reconnu comme un label suivi (aucun champ
# ne le cherche) — pouvait être pris à tort pour la VALEUR d'un champ voisin
# (ex. "Nom") par find_value_for_label, qui ne sait alors pas qu'il s'agit
# d'un texte de label et non d'une donnée. Voir ocr.text_box.extract_labeled_fields.
RECTO_DECOY_LABEL_KEYWORDS: list[list[str]] = [
    ["date de naissance"],
]

VERSO_LABEL_KEYWORDS: dict[str, list[str]] = {
    "code_pays": ["code pays"],
    "numero_electeur": ["numero d'electeur", "electeur"],
    "region": ["region"],
    "departement": ["departement"],
    "arrondissement": ["arrondissement"],
    "commune": ["commune"],
    "lieu_vote": ["lieu de vote"],
    "bureau": ["bureau"],
    "nin": ["nin"],
}
