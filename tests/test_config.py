"""Tests de config.py — détection précoce d'un chemin .env corrompu."""
from __future__ import annotations

import pytest

from cni_ocr.config import _read_path_env


def test_read_path_env_returns_default_when_unset(monkeypatch):
    monkeypatch.delenv("SOME_TEST_PATH_VAR", raising=False)
    assert _read_path_env("SOME_TEST_PATH_VAR", "C:/default/path.exe") == "C:/default/path.exe"


def test_read_path_env_returns_value_when_set(monkeypatch):
    monkeypatch.setenv("SOME_TEST_PATH_VAR", "C:/custom/path.exe")
    assert _read_path_env("SOME_TEST_PATH_VAR", "C:/default/path.exe") == "C:/custom/path.exe"


def test_read_path_env_rejects_tab_character(monkeypatch):
    # Reproduit un bug réel observé en production : ".env" contenant
    # "TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe" a été lu
    # avec "\t" interprété comme une tabulation par le lecteur de .env,
    # corrompant silencieusement le chemin ("\tesseract.exe" -> TAB + "esseract.exe").
    monkeypatch.setenv("SOME_TEST_PATH_VAR", "C:/Program Files/Tesseract-OCR\t esseract.exe")
    with pytest.raises(ValueError, match="caractère de contrôle"):
        _read_path_env("SOME_TEST_PATH_VAR", "C:/default/path.exe")


def test_read_path_env_rejects_newline_character(monkeypatch):
    monkeypatch.setenv("SOME_TEST_PATH_VAR", "C:/path\nwith/newline.exe")
    with pytest.raises(ValueError, match="caractère de contrôle"):
        _read_path_env("SOME_TEST_PATH_VAR", "C:/default/path.exe")
