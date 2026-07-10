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

# Sur macOS avec le Python de python.org, le bundle de certificats CA n'est pas
# configuré par défaut : urllib ne peut alors pas vérifier le TLS et le
# téléchargement des modèles EasyOCR (au premier /extract) échoue avec
# CERTIFICATE_VERIFY_FAILED. On pointe SSL_CERT_FILE vers le bundle certifi
# (dépendance déjà installée) s'il n'est pas déjà défini par l'environnement.
if not os.environ.get("SSL_CERT_FILE"):
    try:
        import certifi

        os.environ["SSL_CERT_FILE"] = certifi.where()
    except ImportError:  # pragma: no cover - certifi est une dépendance
        pass

PROJECT_ROOT = Path(__file__).resolve().parents[2]

TESSERACT_CMD = os.environ.get("TESSERACT_CMD", r"C:\Program Files\Tesseract-OCR\tesseract.exe")
TESSDATA_PREFIX = os.environ.get("TESSDATA_PREFIX", str(PROJECT_ROOT / "tessdata"))

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg2://postgres@127.0.0.1:5432/cni_db")

# Origines autorisées pour le CORS (frontend en dev). Configurable via
# CORS_ORIGINS (liste séparée par des virgules). Le port du dev server de ce
# projet est 8080 (imposé par @lovable.dev/vite-tanstack-config), avec repli
# automatique si occupé ; 5173 (Vite standard) est aussi listé par tolérance.
CORS_ORIGINS: list[str] = [
    origin.strip()
    for origin in os.environ.get(
        "CORS_ORIGINS",
        "http://localhost:8080,http://127.0.0.1:8080,http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

# En dev, le port du frontend peut varier (repli 8081... si 8080 est occupé).
# Ce regex autorise tout localhost/127.0.0.1 quel que soit le port, pour ne pas
# rejouer au chat et à la souris avec les ports. À VIDER en production
# (CORS_ORIGIN_REGEX="") pour ne conserver que la liste blanche CORS_ORIGINS.
CORS_ORIGIN_REGEX: str = os.environ.get(
    "CORS_ORIGIN_REGEX", r"https?://(localhost|127\.0\.0\.1):\d+"
)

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
