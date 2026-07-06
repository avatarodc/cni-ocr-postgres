"""Parsing de la zone MRZ au format TD1 (norme ICAO 9303-3), 3 lignes de 30 caractères.

Disposition des champs (indices 0-based) :

Ligne 1 — "ID<SEN<numero_document<check<optionnel1"
    [0:2]   code document (ex. "ID")
    [2:5]   code pays émetteur (ex. "SEN")
    [5:14]  numéro de document (9 car., '<' = padding)
    [14]    check digit du numéro de document
    [15:30] données optionnelles (15 car., souvent le NIN)

Ligne 2 — "date_naissance<check<sexe<date_expiration<check<nationalite<optionnel2<check_composite"
    [0:6]   date de naissance AAMMJJ
    [6]     check digit (date de naissance)
    [7]     sexe ('M', 'F' ou '<')
    [8:14]  date d'expiration AAMMJJ
    [14]    check digit (date d'expiration)
    [15:18] nationalité (ex. "SEN")
    [18:29] données optionnelles (11 car.)
    [29]    check digit composite (couvre les champs ci-dessus, voir `_composite_input`)

Ligne 3 — "NOM<<PRENOM<PRENOM2" (séparateur '<<' entre nom et prénoms, '<' simple = espace)
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from cni_ocr.mrz.checksum import check_digit_is_valid

TD1_LINE_LENGTH = 30


@dataclass
class Td1ParseResult:
    code_document: str
    code_pays: str
    numero_document: str
    numero_document_valide: bool
    date_naissance: dt.date | None
    date_naissance_valide: bool
    sexe: str | None
    date_expiration: dt.date | None
    date_expiration_valide: bool
    nationalite: str
    nom: str
    prenoms: str
    optionnel1: str
    composite_valide: bool
    erreurs: list[str] = field(default_factory=list)


def _normalize_line(line: str) -> str:
    """Complète ou tronque une ligne OCR à 30 caractères (tolérance bruit OCR)."""
    line = line.strip().upper().replace(" ", "")
    if len(line) < TD1_LINE_LENGTH:
        line = line.ljust(TD1_LINE_LENGTH, "<")
    return line[:TD1_LINE_LENGTH]


def _parse_yymmdd(raw: str, *, assume_future: bool = False) -> dt.date | None:
    """Résout l'ambiguïté de siècle d'une date MRZ à 2 chiffres d'année.

    La même valeur `yy` doit être résolue différemment selon le champ :
    - date de naissance : quasiment toujours dans le passé -> siècle courant
      si `yy` <= année courante à 2 chiffres, sinon siècle précédent (convention
      ICAO standard).
    - date d'expiration : quasiment toujours proche de la date du jour ou dans
      le futur proche (validité de 10-15 ans) -> toujours le siècle courant,
      sauf si cela produirait une date de plus de 30 ans dans le passé (bascule
      sur le siècle suivant, pour rester correct au voisinage d'un changement
      de siècle). Sans cette distinction, une expiration '30' (2030) était
      lue comme 1930.
    """
    if not raw.isdigit() or len(raw) != 6:
        return None
    yy, mm, dd = int(raw[0:2]), int(raw[2:4]), int(raw[4:6])

    today = dt.date.today()
    current_century = (today.year // 100) * 100
    current_yy = today.year % 100

    if assume_future:
        century = current_century if yy >= current_yy - 30 else current_century + 100
    else:
        century = current_century if yy <= current_yy + 1 else current_century - 100

    try:
        return dt.date(century + yy, mm, dd)
    except ValueError:
        return None


def _composite_input(line1: str, line2: str) -> str:
    return line1[5:30] + line2[0:7] + line2[8:15] + line2[18:29]


def parse_td1(line1: str, line2: str, line3: str) -> Td1ParseResult:
    line1 = _normalize_line(line1)
    line2 = _normalize_line(line2)
    line3 = _normalize_line(line3)

    erreurs: list[str] = []

    code_document = line1[0:2].replace("<", "")
    code_pays = line1[2:5].replace("<", "")
    numero_document = line1[5:14].replace("<", "")
    numero_document_valide = check_digit_is_valid(line1[5:14], line1[14])
    if not numero_document_valide:
        erreurs.append("check digit du numéro de document invalide")
    optionnel1 = line1[15:30].replace("<", "")

    date_naissance = _parse_yymmdd(line2[0:6])
    date_naissance_valide = check_digit_is_valid(line2[0:6], line2[6])
    if date_naissance is None:
        erreurs.append("date de naissance MRZ illisible")
    elif not date_naissance_valide:
        erreurs.append("check digit de la date de naissance invalide")

    sexe_raw = line2[7]
    sexe = sexe_raw if sexe_raw in ("M", "F") else None

    date_expiration = _parse_yymmdd(line2[8:14], assume_future=True)
    date_expiration_valide = check_digit_is_valid(line2[8:14], line2[14])
    if date_expiration is None:
        erreurs.append("date d'expiration MRZ illisible")
    elif not date_expiration_valide:
        erreurs.append("check digit de la date d'expiration invalide")

    nationalite = line2[15:18].replace("<", "")

    composite_valide = check_digit_is_valid(_composite_input(line1, line2), line2[29])
    if not composite_valide:
        erreurs.append("check digit composite invalide")

    nom, _, prenoms = line3.partition("<<")
    nom = nom.replace("<", " ").strip()
    prenoms = prenoms.replace("<", " ").strip()

    return Td1ParseResult(
        code_document=code_document,
        code_pays=code_pays,
        numero_document=numero_document,
        numero_document_valide=numero_document_valide,
        date_naissance=date_naissance,
        date_naissance_valide=date_naissance_valide,
        sexe=sexe,
        date_expiration=date_expiration,
        date_expiration_valide=date_expiration_valide,
        nationalite=nationalite,
        nom=nom,
        prenoms=prenoms,
        optionnel1=optionnel1,
        composite_valide=composite_valide,
        erreurs=erreurs,
    )
