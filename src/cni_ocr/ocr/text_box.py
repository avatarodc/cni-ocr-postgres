"""Structure générique de boîte de texte détectée + appariement label -> valeur.

Indépendant du moteur de détection (EasyOCR ici) : n'importe quelle source
capable de renvoyer une liste de `TextBox` (texte + position) peut réutiliser
cette logique d'appariement.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher


@dataclass(frozen=True)
class TextBox:
    text: str
    confidence: float
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def y_center(self) -> float:
        return (self.y0 + self.y1) / 2


def _normalize(text: str) -> str:
    """Minuscules, sans accents, espaces compressés — pour un matching de
    label tolérant aux variantes OCR (accents ratés, casse)."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(stripped.lower().split())


_SHORT_KEYWORD_LENGTH = 5  # cf. docstring find_label_box: seuil mot entier vs sous-chaîne


def find_label_box(boxes: list[TextBox], keywords: list[str], *, allow_fuzzy: bool = True) -> TextBox | None:
    """Trouve la première boîte dont le texte contient un des mots-clés.

    Deux stratégies selon la longueur du mot-clé (normalisé, sans espace) :
    - mots-clés courts (< 5 caractères, ex. "nom", "nin") : match par MOT
      ENTIER uniquement. "nom" est une sous-chaîne de "prénoms" ("préNOMs"),
      un simple test de sous-chaîne confondrait donc les deux labels.
    - mots-clés longs (>= 5 caractères, ex. "identite") : match par
      sous-chaîne, y compris à l'intérieur d'un mot. Nécessaire car EasyOCR
      fusionne parfois un label avec l'apostrophe qui le précède/suit (ex.
      "d'identité" lu "didentité") — un match mot-entier raterait ce cas,
      et le risque de faux positif est négligeable pour un mot-clé aussi
      spécifique.

    Les mots-clés doivent être fournis du plus spécifique au plus générique
    par l'appelant. Renvoie le premier match dans l'ordre des boîtes (haut
    vers bas) parmi les correspondances exactes, ce qui suffit car chaque
    label n'apparaît qu'une fois sur une CNI.

    Si aucune boîte ne correspond exactement, tente par défaut un repli
    approximatif (distance d'édition, `_fuzzy_best_match`) : nécessaire sur
    des photos de moins bonne qualité où EasyOCR déforme un label au-delà
    d'une simple fusion d'apostrophe (ex. "Taille" lu "Tallle"). Désactivable
    (`allow_fuzzy=False`) pour un mot-clé dont la phrase est trop proche d'un
    autre texte présent sur la carte : "lieu de naissance" et "date de
    naissance" partagent deux mots sur trois, un OCR dégradé de l'un ("Dole
    de naissance") matche alors l'autre par erreur avec un score élevé — mieux
    vaut ne rien extraire que d'extraire la mauvaise valeur avec confiance.
    """
    normalized_keywords = [_normalize(k) for k in keywords]
    for box in boxes:
        box_words = _normalize(box.text).split()
        box_text_joined = "".join(box_words)  # espaces retirés: tolère un mot fusionné/scindé différemment
        for keyword in normalized_keywords:
            is_short_single_word = " " not in keyword and len(keyword) < _SHORT_KEYWORD_LENGTH
            if is_short_single_word:
                if keyword in box_words:
                    return box
            elif keyword.replace(" ", "") in box_text_joined:
                return box

    return _fuzzy_best_match(boxes, normalized_keywords) if allow_fuzzy else None


_FUZZY_MATCH_THRESHOLD = 0.75


def _fuzzy_best_match(boxes: list[TextBox], normalized_keywords: list[str]) -> TextBox | None:
    """Repli par similarité de chaîne (difflib) quand aucun match exact/sous-
    chaîne n'a été trouvé. Compare chaque mot-clé au texte complet de chaque
    boîte ; ne considère que les mots-clés d'au moins `_SHORT_KEYWORD_LENGTH`
    caractères, pour ne pas risquer de faux positifs sur des labels courts et
    ambigus (ex. "nom") où une tolérance aux fautes est plus dangereuse
    qu'utile."""
    best: tuple[float, TextBox] | None = None
    for box in boxes:
        box_text = "".join(_normalize(box.text).split())
        for keyword in normalized_keywords:
            keyword_joined = keyword.replace(" ", "")
            if len(keyword_joined) < _SHORT_KEYWORD_LENGTH:
                continue
            ratio = SequenceMatcher(None, keyword_joined, box_text).ratio()
            if ratio >= _FUZZY_MATCH_THRESHOLD and (best is None or ratio > best[0]):
                best = (ratio, box)
    return best[1] if best else None


def find_value_for_label(
    boxes: list[TextBox],
    label: TextBox,
    *,
    max_vertical_gap: float = 0.06,
    max_horizontal_gap: float = 0.15,
    horizontal_tolerance: float = 0.05,
    same_row_y_tolerance: float = 0.02,
    vertical_overlap_tolerance: float = 0.025,
) -> TextBox | None:
    """Trouve la valeur associée à un label, parmi deux dispositions observées
    sur la CNI: valeur sur la même ligne à droite (ex. "NIN  1751...") ou
    valeur juste en dessous du label (disposition la plus fréquente). Les
    distances sont exprimées en fractions de la hauteur/largeur de l'image
    (les boîtes sont supposées déjà normalisées en coordonnées 0-1).

    Les deux dispositions sont cherchées en deux passes strictement
    priorisées (même ligne d'abord) plutôt qu'en comparant une distance
    unique toutes dispositions confondues: un alignement sur la même ligne
    est un signal beaucoup plus fiable qu'une simple proximité géométrique,
    et le comparer à un score "en dessous" fait parfois gagner à tort un
    candidat en dessous plus proche en distance brute mais sans rapport
    (ex. le label du champ suivant).

    `vertical_overlap_tolerance` autorise la valeur à chevaucher légèrement
    le bas du label (au lieu d'exiger un dessous strict) : la boîte EasyOCR
    d'un label inclut parfois un peu de marge basse (descendantes de police),
    ce qui peut faire chevaucher de 1 à 2% la ligne suivante même quand les
    deux textes sont visuellement bien séparés — un seuil à 0 ratait alors
    des valeurs pourtant correctement positionnées (ex. numéro de carte juste
    sous son label).
    """
    same_row_candidates = [
        (box.x0 - label.x1, box)
        for box in boxes
        if box is not label
        and box.text.strip() != label.text.strip()
        and abs(box.y_center - label.y_center) <= same_row_y_tolerance
        and box.x0 >= label.x1 - 0.01
        and box.x0 - label.x1 <= max_horizontal_gap
    ]
    if same_row_candidates:
        return min(same_row_candidates, key=lambda item: item[0])[1]

    below_candidates = [
        (box.y0 - label.y1, box)
        for box in boxes
        if box is not label
        and box.text.strip() != label.text.strip()
        and box.y0 >= label.y1 - vertical_overlap_tolerance
        and box.y0 - label.y1 <= max_vertical_gap
        and box.x0 <= label.x1 + horizontal_tolerance
        and box.x1 >= label.x0 - horizontal_tolerance
    ]
    if below_candidates:
        return min(below_candidates, key=lambda item: item[0])[1]

    return None


def extract_labeled_fields(
    boxes: list[TextBox],
    label_keywords: dict[str, list[str]],
    *,
    no_fuzzy_fields: frozenset[str] = frozenset(),
    decoy_label_keywords: list[list[str]] = (),
) -> dict[str, str | None]:
    """Pour chaque champ de `label_keywords`, cherche son label puis la valeur
    associée. Renvoie le texte brut de la valeur (ou None si label/valeur
    introuvable) — le nettoyage/validation métier reste à la charge de
    l'appelant (cni_ocr.structuring.validators).

    Localise d'abord TOUS les labels (des champs suivis ET des "leurres" —
    voir `decoy_label_keywords`) avant de chercher la moindre valeur, et
    exclut ensuite ces boîtes-labels des candidats valeur pour chaque champ :
    sans ça, le label d'un autre champ (ex. "Région", juste sous "Numéro
    d'électeur" sur la carte) peut être géométriquement le candidat le plus
    proche et se faire passer pour la valeur — deux labels consécutifs sans
    valeur entre eux, cas fréquent vu la densité des champs sur la CNI.

    `no_fuzzy_fields` désactive le repli approximatif (voir `find_label_box`)
    pour les champs listés, dont le mot-clé est trop proche d'un autre texte
    présent sur la carte (ex. "lieu_naissance" vs "date de naissance").

    `decoy_label_keywords` : labels physiquement présents sur la carte mais
    pour un champ qu'on n'extrait pas (ex. "date de naissance", stockée
    seulement via la MRZ). Sans les inclure dans l'exclusion, un tel label —
    non reconnu comme un label suivi puisqu'aucun champ ne le cherche —
    pourrait être pris à tort pour la valeur d'un champ voisin.
    """
    label_boxes: dict[str, TextBox] = {}
    for field, keywords in label_keywords.items():
        label = find_label_box(boxes, keywords, allow_fuzzy=field not in no_fuzzy_fields)
        if label is not None:
            label_boxes[field] = label

    decoy_boxes = [
        box for keywords in decoy_label_keywords if (box := find_label_box(boxes, keywords)) is not None
    ]

    other_label_ids_by_field = {
        field: {id(b) for f, b in label_boxes.items() if f != field} | {id(b) for b in decoy_boxes}
        for field in label_boxes
    }

    result: dict[str, str | None] = {field: None for field in label_keywords}
    for field, label in label_boxes.items():
        excluded_ids = other_label_ids_by_field[field]
        candidate_boxes = [b for b in boxes if id(b) not in excluded_ids]
        value = find_value_for_label(candidate_boxes, label)
        result[field] = value.text if value is not None else None
    return result
