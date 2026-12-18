"""Vérifie que les huit fichiers Parquet CIC-IDS2017 sont lisibles.

Le détail de l'exploration est dans
notebooks/01-premiere-analyse-logique.ipynb. Ce script ne modifie rien.
"""

import sys
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from nom_du_projet.data import decompresser_si_besoin, lister_fichiers_bruts


def main() -> None:
    decompresser_si_besoin()
    for fichier in lister_fichiers_bruts():
        meta = pq.ParquetFile(fichier)
        labels = pd.read_parquet(fichier, columns=["Label"])
        print(f"\n{fichier.name}")
        print(f"  lignes : {meta.metadata.num_rows}")
        print(f"  colonnes : {len(meta.schema.names)}")
        print(labels["Label"].astype(str).str.strip().value_counts().to_string())


if __name__ == "__main__":
    main()
