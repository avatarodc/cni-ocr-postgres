"""Outil de débogage : dessine une zone à la souris et imprime ses coordonnées relatives.

Hérité de l'époque des zones de crop fixes (RECTO_ZONES/VERSO_ZONES/MRZ_LINE_ZONES,
abandonnées au profit d'EasyOCR + appariement label -> valeur, voir ocr/recto.py).
Reste utile pour inspecter visuellement une zone de l'image pendant un débogage
ponctuel (ex. vérifier où tombe la bande MRZ détectée par _locate_mrz_band).

Affiche l'image prétraitée (redressée, largeur canonique) et laisse dessiner un
rectangle à la souris pour chaque champ demandé. Imprime les coordonnées
relatives (0.0-1.0) correspondantes.

Usage:
    python scripts/calibrate_zones.py data/samples/recto/exemple1.jpg numero_cni prenom nom ...
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import cv2

from cni_ocr.preprocessing.image_ops import preprocess_card


def calibrate(image_path: str, field_names: list[str]) -> None:
    image = preprocess_card(image_path)
    height, width = image.shape[:2]

    print(f"Image canonique: {width}x{height}px. Dessinez chaque zone puis validez (ENTRÉE/ESPACE).")
    for field_name in field_names:
        x, y, box_width, box_height = cv2.selectROI(
            f"Zone: {field_name} (ENTRÉE pour valider, ESC pour passer)",
            image,
            showCrosshair=True,
        )
        cv2.destroyAllWindows()
        if box_width == 0 or box_height == 0:
            print(f'  "{field_name}": IGNORÉ (ROI vide)')
            continue
        x0, y0 = x / width, y / height
        x1, y1 = (x + box_width) / width, (y + box_height) / height
        print(f'    "{field_name}": RelativeZone({x0:.3f}, {y0:.3f}, {x1:.3f}, {y1:.3f}),')


def main() -> int:
    if len(sys.argv) < 3:
        print(f"Usage: python {sys.argv[0]} <image> <champ1> [champ2 ...]", file=sys.stderr)
        return 1
    calibrate(sys.argv[1], sys.argv[2:])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
