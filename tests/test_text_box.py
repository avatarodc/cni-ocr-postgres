"""Tests de l'appariement label -> valeur, avec des boîtes synthétiques
(indépendant du moteur de détection réel)."""
from __future__ import annotations

from cni_ocr.ocr.text_box import TextBox, extract_labeled_fields, find_label_box, find_value_for_label


def _box(text: str, x0: float, y0: float, x1: float, y1: float) -> TextBox:
    return TextBox(text=text, confidence=0.9, x0=x0, y0=y0, x1=x1, y1=y1)


def test_find_label_box_matches_case_and_accent_insensitive():
    boxes = [_box("PRENOMS", 0.3, 0.3, 0.5, 0.35), _box("IBRAHIMA", 0.3, 0.36, 0.5, 0.41)]
    label = find_label_box(boxes, ["Prénoms"])
    assert label is not None
    assert label.text == "PRENOMS"


def test_find_label_box_specific_keyword_avoids_header_collision():
    # Le bandeau titre "CARTE D'IDENTITE CEDEAO" contient aussi "identite" —
    # un mot-clé trop générique matcherait le titre au lieu du vrai label
    # "N de la carte d'identite" plus bas sur la carte.
    boxes = [
        _box("CARTE D'IDENTITE CEDEAO", 0.2, 0.09, 0.7, 0.15),
        _box("N de la carte didentite", 0.33, 0.20, 0.56, 0.24),
        _box("1 01 19980302 00003 7", 0.33, 0.24, 0.65, 0.29),
    ]
    label = find_label_box(boxes, ["de la carte"])
    assert label is not None
    assert label.text == "N de la carte didentite"


def test_find_label_box_matches_word_merged_by_ocr_apostrophe_loss():
    # EasyOCR lit parfois "d'identité" comme un seul mot fusionné "didentite"
    # (apostrophe perdue) — le mot-clé long doit quand même matcher.
    boxes = [_box("N de la carte didentite", 0.3, 0.2, 0.6, 0.25)]
    label = find_label_box(boxes, ["identite"])
    assert label is not None


def test_find_label_box_fuzzy_fallback_tolerates_ocr_typo():
    # "Taille" parfois lu "Tallle" sur des photos de moins bonne qualité —
    # pas de sous-chaîne exacte, mais assez proche pour le repli flou.
    boxes = [_box("Tallle", 0.3, 0.2, 0.5, 0.25), _box("187 cm", 0.3, 0.26, 0.5, 0.30)]
    label = find_label_box(boxes, ["taille"])
    assert label is not None
    assert label.text == "Tallle"


def test_find_label_box_does_not_confuse_nom_with_prenoms():
    # "nom" est une sous-chaîne de "prénoms" ("préNOMs") — le match doit être
    # par mot entier, pas par sous-chaîne, sinon "Nom" matcherait la boîte
    # "Prénoms" rencontrée avant elle dans l'ordre de lecture.
    boxes = [
        _box("Prenoms", 0.3, 0.3, 0.5, 0.35),
        _box("IBRAHIMA", 0.3, 0.36, 0.5, 0.41),
        _box("Nom", 0.3, 0.42, 0.5, 0.47),
        _box("DIALLO", 0.3, 0.48, 0.5, 0.53),
    ]
    label = find_label_box(boxes, ["nom"])
    assert label is not None
    assert label.text == "Nom"


def test_find_value_below_label():
    label = _box("Nom", 0.33, 0.40, 0.40, 0.44)
    value = _box("DIALLO", 0.33, 0.45, 0.45, 0.50)
    other = _box("Sexe", 0.60, 0.40, 0.65, 0.44)

    result = find_value_for_label([label, value, other], label)

    assert result is value


def test_find_value_below_label_tolerates_slight_bbox_overlap():
    # Reproduit un cas réel: la boîte EasyOCR du label "N de la carte
    # didentite" (y1=0.253) chevauche de 1.1% la valeur juste en dessous
    # (y0=0.242) à cause de la marge basse incluse dans sa bounding box —
    # sans tolérance, la valeur était ratée alors qu'elle est bien positionnée.
    label = _box("N de la carte didentite", 0.33, 0.211, 0.60, 0.253)
    value = _box("1 01 19990101 00099", 0.33, 0.242, 0.65, 0.296)

    result = find_value_for_label([label, value], label)

    assert result is value


def test_find_value_to_the_right_of_label():
    label = _box("NIN", 0.35, 0.55, 0.39, 0.59)
    value = _box("9 999 9999 99999", 0.40, 0.552, 0.65, 0.59)

    result = find_value_for_label([label, value], label)

    assert result is value


def test_find_value_picks_closest_when_multiple_candidates_qualify():
    label = _box("Nom", 0.33, 0.40, 0.40, 0.44)
    close_value = _box("DIALLO", 0.33, 0.45, 0.45, 0.50)
    far_value = _box("SOMETHING", 0.33, 0.55, 0.45, 0.60)

    result = find_value_for_label([label, close_value, far_value], label)

    assert result is close_value


def test_find_value_returns_none_when_nothing_qualifies():
    label = _box("Nom", 0.33, 0.40, 0.40, 0.44)
    unrelated = _box("ECOWAS", 0.05, 0.05, 0.20, 0.10)

    result = find_value_for_label([label, unrelated], label)

    assert result is None


def test_no_fuzzy_fields_prevents_false_positive_on_similar_phrase():
    # "Date de naissance" mal lu "Dole de naissance" ressemble trop à "lieu
    # de naissance" (2 mots communs sur 3) pour un repli flou sans danger:
    # sans la protection, sa valeur ("20/08/1999", une DATE) serait extraite
    # à tort comme lieu_naissance.
    boxes = [
        _box("Dole de naissance", 0.3, 0.3, 0.55, 0.35),
        _box("20/08/1999", 0.3, 0.36, 0.45, 0.40),
    ]
    keywords = {"lieu_naissance": ["lieu de naissance"]}

    with_fuzzy = extract_labeled_fields(boxes, keywords)
    without_fuzzy = extract_labeled_fields(boxes, keywords, no_fuzzy_fields=frozenset({"lieu_naissance"}))

    assert with_fuzzy["lieu_naissance"] == "20/08/1999"  # démontre le bug sans la protection
    assert without_fuzzy["lieu_naissance"] is None  # protégé: mieux vaut rien qu'une date à la place d'un lieu


def test_extract_labeled_fields_does_not_mistake_another_label_for_a_value():
    # Reproduit le layout réel du verso: "Numéro d'électeur" a sa valeur sur
    # la même ligne à droite, mais le label suivant ("Région") est
    # géométriquement plus proche en distance brute — sans exclusion des
    # labels connus, il serait retenu à tort comme valeur.
    boxes = [
        _box("Numero d'electeur", 0.068, 0.152, 0.252, 0.188),
        _box("900000001", 0.283, 0.142, 0.429, 0.194),
        _box("Region", 0.066, 0.197, 0.142, 0.236),
        _box("DAKAR", 0.068, 0.230, 0.177, 0.277),
    ]
    keywords = {"numero_electeur": ["numero d'electeur"], "region": ["region"]}

    result = extract_labeled_fields(boxes, keywords)

    assert result["numero_electeur"] == "900000001"
    assert result["region"] == "DAKAR"


def test_decoy_label_keywords_prevent_untracked_label_from_being_read_as_a_value():
    # Reproduit un bug réel observé sur une photo de moindre qualité: "Nom"
    # n'a pas de valeur détectée juste en dessous (le nom lui-même n'a pas
    # été lu par l'OCR), et le prochain texte dans la zone de tolérance est
    # le label "Date de naissance" (jamais recherché comme label puisqu'aucun
    # champ ne le suit) — sans decoy_label_keywords, il est retenu à tort
    # comme valeur de "nom".
    boxes = [
        _box("Nom", 0.337, 0.384, 0.388, 0.416),
        _box("Dole de naissance", 0.338, 0.465, 0.517, 0.501),
    ]
    keywords = {"nom": ["nom"]}

    without_decoy = extract_labeled_fields(boxes, keywords)
    with_decoy = extract_labeled_fields(boxes, keywords, decoy_label_keywords=[["date de naissance"]])

    assert without_decoy["nom"] == "Dole de naissance"  # démontre le bug sans la protection
    assert with_decoy["nom"] is None  # protégé: mieux vaut rien qu'un label pris pour une valeur
