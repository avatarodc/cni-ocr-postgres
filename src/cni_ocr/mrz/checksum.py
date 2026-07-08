"""Calcul du chiffre de contrôle (check digit) ICAO 9303, utilisé par le format TD1.

Algorithme : chaque caractère est converti en valeur numérique (chiffre -> lui-même,
'A'-'Z' -> 10-35, '<' -> 0), multiplié par un poids cyclique [7, 3, 1], puis la somme
des produits est réduite modulo 10.
"""
from __future__ import annotations

_WEIGHTS = (7, 3, 1)


def _char_value(char: str) -> int:
    if char.isdigit():
        return int(char)
    if char == "<":
        return 0
    if "A" <= char <= "Z":
        return ord(char) - ord("A") + 10
    raise ValueError(f"Caractère MRZ invalide: {char!r}")


def compute_check_digit(data: str) -> int:
    """Calcule le check digit ICAO 9303 pour la chaîne `data`."""
    total = sum(_char_value(c) * _WEIGHTS[i % 3] for i, c in enumerate(data))
    return total % 10


def check_digit_is_valid(data: str, check_digit: str) -> bool:
    """Compare le check digit fourni (caractère MRZ, '<' compte comme 0) au calculé.

    Renvoie False — jamais d'exception — si `check_digit` ou `data` contient un
    caractère qui n'est ni un chiffre, ni une lettre A-Z, ni '<'. Un caractère
    de contrôle mal lu par l'OCR (ex. lettre insérée à la place d'un chiffre,
    accent résiduel) est un cas attendu sur une ligne MRZ réelle, pas une
    erreur de programme : ça signifie simplement que la ligne est illisible
    à cet endroit, donc que le check digit est invalide — pas un crash.
    """
    if check_digit != "<" and not check_digit.isdigit():
        return False
    try:
        expected = compute_check_digit(data)
    except ValueError:
        return False
    provided = 0 if check_digit == "<" else int(check_digit)
    return expected == provided
