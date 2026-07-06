"""Prétraitement des images de CNI: redressement, recadrage, débruitage (OpenCV).

Pipeline typique (voir preprocess_card()):
    load_image -> find_card_contour -> warp_perspective (ou deskew_fallback)
    -> resize_canonical -> to_grayscale -> enhance_contrast -> denoise

`resize_canonical` est une étape obligatoire avant tout crop_zone(): les zones de
`config.py` sont exprimées en coordonnées relatives et supposent une largeur fixe.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from cni_ocr.config import CANONICAL_WIDTH, RelativeZone


def load_image(path: str | Path) -> np.ndarray:
    image = cv2.imread(str(path))
    if image is None:
        raise FileNotFoundError(f"Image illisible ou introuvable: {path}")
    return image


def find_card_contour(image: np.ndarray) -> np.ndarray | None:
    """Détecte le quadrilatère de la carte sur fond contrasté (photo/scan).

    Renvoie 4 points (coins) ou None si aucun contour quadrilatéral plausible
    n'est trouvé (ex. scan déjà cadré pile sur les bords de l'image).
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)
    edges = cv2.dilate(edges, np.ones((5, 5), np.uint8), iterations=1)

    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None

    image_area = image.shape[0] * image.shape[1]
    candidates = sorted(contours, key=cv2.contourArea, reverse=True)[:5]

    for contour in candidates:
        area = cv2.contourArea(contour)
        if area < 0.2 * image_area:
            continue
        perimeter = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * perimeter, True)
        if len(approx) == 4:
            return approx.reshape(4, 2).astype("float32")

    return None


def _order_corners(points: np.ndarray) -> np.ndarray:
    """Ordonne 4 points en (haut-gauche, haut-droite, bas-droite, bas-gauche)."""
    ordered = np.zeros((4, 2), dtype="float32")
    sums = points.sum(axis=1)
    diffs = np.diff(points, axis=1)
    ordered[0] = points[np.argmin(sums)]
    ordered[2] = points[np.argmax(sums)]
    ordered[1] = points[np.argmin(diffs)]
    ordered[3] = points[np.argmax(diffs)]
    return ordered


def warp_perspective(image: np.ndarray, corners: np.ndarray) -> np.ndarray:
    """Redresse et recadre l'image sur le quadrilatère détecté (une seule opération)."""
    top_left, top_right, bottom_right, bottom_left = _order_corners(corners)

    width = int(max(
        np.linalg.norm(top_right - top_left),
        np.linalg.norm(bottom_right - bottom_left),
    ))
    height = int(max(
        np.linalg.norm(bottom_left - top_left),
        np.linalg.norm(bottom_right - top_right),
    ))

    destination = np.array(
        [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]],
        dtype="float32",
    )
    transform = cv2.getPerspectiveTransform(
        np.array([top_left, top_right, bottom_right, bottom_left], dtype="float32"),
        destination,
    )
    return cv2.warpPerspective(image, transform, (width, height))


def deskew_fallback(image: np.ndarray) -> np.ndarray:
    """Redresse par angle dominant (transformée de Hough) quand aucun contour
    de carte n'est détectable — cas d'un scan déjà cadré sur les bords."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 50, 150)
    lines = cv2.HoughLines(edges, 1, np.pi / 180, threshold=150)
    if lines is None:
        return image

    angles = []
    for line in lines:
        rho, theta = line[0]
        angle = (theta - np.pi / 2) * 180 / np.pi
        if -45 < angle < 45:
            angles.append(angle)
    if not angles:
        return image

    median_angle = float(np.median(angles))
    height, width = image.shape[:2]
    rotation_matrix = cv2.getRotationMatrix2D((width / 2, height / 2), median_angle, 1.0)
    return cv2.warpAffine(image, rotation_matrix, (width, height), flags=cv2.INTER_CUBIC)


def resize_canonical(image: np.ndarray, target_width: int = CANONICAL_WIDTH) -> np.ndarray:
    height, width = image.shape[:2]
    scale = target_width / width
    return cv2.resize(image, (target_width, int(height * scale)), interpolation=cv2.INTER_CUBIC)


def to_grayscale(image: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def enhance_contrast(gray_image: np.ndarray) -> np.ndarray:
    """CLAHE: compense l'éclairage inégal des photos prises au téléphone."""
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    return clahe.apply(gray_image)


def denoise(gray_image: np.ndarray) -> np.ndarray:
    """Débruitage préservant les contours du texte (mieux qu'un flou gaussien)."""
    return cv2.bilateralFilter(gray_image, d=9, sigmaColor=75, sigmaSpace=75)


def binarize(gray_image: np.ndarray) -> np.ndarray:
    """Seuillage adaptatif. À valider empiriquement: Tesseract 5 gère souvent
    bien le niveau de gris seul — ne pas sur-binariser par défaut."""
    return cv2.adaptiveThreshold(
        gray_image, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 11
    )


def crop_zone(image: np.ndarray, zone: RelativeZone) -> np.ndarray:
    """Découpe une sous-zone à partir de coordonnées relatives (0.0-1.0)."""
    height, width = image.shape[:2]
    x0, y0 = int(zone.x0 * width), int(zone.y0 * height)
    x1, y1 = int(zone.x1 * width), int(zone.y1 * height)
    return image[y0:y1, x0:x1]


def preprocess_card(path: str | Path) -> np.ndarray:
    """Pipeline complet: charge, redresse/recadre, normalise la taille, améliore
    le contraste et débruite. Renvoie une image en niveaux de gris prête pour
    le crop par zones puis l'OCR."""
    image = load_image(path)

    corners = find_card_contour(image)
    straightened = warp_perspective(image, corners) if corners is not None else deskew_fallback(image)

    resized = resize_canonical(straightened)
    gray = to_grayscale(resized)
    contrasted = enhance_contrast(gray)
    return denoise(contrasted)
