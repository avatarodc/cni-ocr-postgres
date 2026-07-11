"""Tests de preprocessing/image_ops.py."""
from __future__ import annotations

import cv2
import numpy as np
import pytest

from cni_ocr.preprocessing.image_ops import load_image


@pytest.fixture
def sample_png(tmp_path):
    """Écrit une petite image PNG valide sur disque et renvoie son chemin de base (sans nom)."""
    image = np.zeros((10, 10, 3), dtype=np.uint8)
    image[:] = (0, 128, 255)

    def _write(filename: str):
        path = tmp_path / filename
        ok, encoded = cv2.imencode(".png", image)
        assert ok
        path.write_bytes(encoded.tobytes())
        return path

    return _write


def test_load_image_reads_valid_file(sample_png):
    path = sample_png("plain.png")
    image = load_image(path)
    assert image.shape == (10, 10, 3)


def test_load_image_reads_path_with_accents_and_apostrophe(sample_png):
    # Reproduit un bug réel observé en production : un fichier uploadé nommé
    # "carte d'identité.png" (accent + apostrophe) faisait échouer cv2.imread
    # silencieusement sous Windows (renvoie None au lieu de lever une erreur),
    # remontant en "fichier introuvable" alors que le fichier existait bien.
    path = sample_png("carte d'identité.png")
    image = load_image(path)
    assert image.shape == (10, 10, 3)


def test_load_image_raises_filenotfounderror_for_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_image(tmp_path / "nexiste_pas.png")


def test_load_image_raises_filenotfounderror_for_corrupt_file(tmp_path):
    corrupt = tmp_path / "corrompu.png"
    corrupt.write_bytes(b"ceci n'est pas une image")
    with pytest.raises(FileNotFoundError):
        load_image(corrupt)
