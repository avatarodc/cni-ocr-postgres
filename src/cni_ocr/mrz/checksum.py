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
    """Compare le check digit fourni (caractère MRZ, '<' compte comme 0) au calculé."""
    expected = compute_check_digit(data)
    provided = 0 if check_digit == "<" else int(check_digit)
    return expected == provided
