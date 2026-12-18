"""Lance la modélisation et l'évaluation.

Usage, depuis la racine du projet :

    python scripts/run_pipeline.py
    python scripts/run_pipeline.py --reconstruire
"""

import argparse
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from nom_du_projet.pipeline import executer


def main() -> None:
    analyseur = argparse.ArgumentParser(
        description="Entraîne et évalue le système hybride de détection d'intrusions."
    )
    analyseur.add_argument(
        "--reconstruire",
        action="store_true",
        help="Recalcule l'échantillon même s'il existe déjà.",
    )
    analyseur.add_argument(
        "--sans-lofo",
        action="store_true",
        help="Saute l'expérience Leave-One-Attack-Family-Out.",
    )
    analyseur.add_argument(
        "--sans-shap",
        action="store_true",
        help="Saute les explications SHAP.",
    )
    args = analyseur.parse_args()
    executer(
        reconstruire=args.reconstruire,
        avec_lofo=not args.sans_lofo,
        avec_shap=not args.sans_shap,
    )


if __name__ == "__main__":
    main()
