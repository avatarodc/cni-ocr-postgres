"""Exécute le pipeline sur toutes les images de data/samples/, compare au
ground_truth.csv et calcule le taux de complétion et le taux d'exactitude
par champ (voir §5 du plan de projet / rapport final).

Usage:
    python scripts/run_batch_test.py
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cni_ocr.pipeline import process_cni

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SAMPLES_DIR = PROJECT_ROOT / "data" / "samples"
GROUND_TRUTH_PATH = SAMPLES_DIR / "ground_truth.csv"
RESULTS_PATH = PROJECT_ROOT / "report" / "results.csv"

FIELDS = [
    "numero_cni", "prenom", "nom", "sexe", "taille", "lieu_naissance",
    "date_delivrance", "date_expiration", "centre_enregistrement", "adresse_domicile",
    "code_pays", "numero_electeur", "region", "departement", "arrondissement",
    "commune", "lieu_vote", "bureau", "nin", "mrz_ligne1", "mrz_ligne2", "mrz_ligne3",
]


def _normalize(value: object) -> str:
    """Normalise une valeur pour comparaison (casse, espaces, dates en str)."""
    if value is None:
        return ""
    return " ".join(str(value).split()).strip().upper()


def load_ground_truth() -> dict[str, dict[str, str]]:
    with GROUND_TRUTH_PATH.open(encoding="utf-8") as f:
        return {row["image_id"]: row for row in csv.DictReader(f)}


def extract_image(image_id: str) -> dict[str, object]:
    recto_path = SAMPLES_DIR / "recto" / f"{image_id}_recto.jpeg"
    verso_path = SAMPLES_DIR / "verso" / f"{image_id}_verso.jpeg"
    result = process_cni(str(recto_path), str(verso_path))
    return {**result["recto"], **result["verso"]}


def main() -> int:
    ground_truth = load_ground_truth()
    if not ground_truth:
        print("Aucune image dans ground_truth.csv — rien à tester.", file=sys.stderr)
        return 1

    rows = []
    field_totals = {field: {"complete": 0, "correct": 0, "total": 0} for field in FIELDS}

    for image_id, truth in ground_truth.items():
        extracted = extract_image(image_id)
        for field in FIELDS:
            expected = _normalize(truth.get(field))
            if not expected:
                continue
            got = _normalize(extracted.get(field))
            is_complete = bool(got)
            is_correct = got == expected

            field_totals[field]["total"] += 1
            field_totals[field]["complete"] += int(is_complete)
            field_totals[field]["correct"] += int(is_correct)

            rows.append({
                "image_id": image_id,
                "champ": field,
                "attendu": truth.get(field, ""),
                "extrait": extracted.get(field),
                "complet": is_complete,
                "correct": is_correct,
            })

    RESULTS_PATH.parent.mkdir(exist_ok=True)
    with RESULTS_PATH.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["image_id", "champ", "attendu", "extrait", "complet", "correct"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"{'Champ':25s} {'Complétion':>12s} {'Exactitude':>12s}")
    total_complete = total_correct = total_count = 0
    for field, stats in field_totals.items():
        if stats["total"] == 0:
            continue
        completion_rate = stats["complete"] / stats["total"]
        accuracy_rate = stats["correct"] / stats["total"]
        total_complete += stats["complete"]
        total_correct += stats["correct"]
        total_count += stats["total"]
        print(f"{field:25s} {completion_rate:11.0%} {accuracy_rate:11.0%}")

    if total_count:
        print("-" * 50)
        print(f"{'GLOBAL':25s} {total_complete / total_count:11.0%} {total_correct / total_count:11.0%}")

    print(f"\nDétail par champ écrit dans {RESULTS_PATH.relative_to(PROJECT_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
