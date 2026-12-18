"""Prototype : annote des flux déjà extraits.

Le fichier d'entrée est un CSV ou un Parquet avec les mêmes colonnes
que CIC-IDS2017. La colonne Label est facultative. Si elle est présente,
elle est affichée à côté de la prédiction, mais elle n'est pas utilisée
par les modèles.

Usage :

    python scripts/prototype.py
    python scripts/prototype.py --fichier data/processed/exemple_flux.csv
"""

import argparse
import sys
from pathlib import Path

import joblib
import pandas as pd

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from nom_du_projet import config
from nom_du_projet.data import nettoyer_dataframe
from nom_du_projet.modeles import (
    erreur_reconstruction,
    erreurs_par_variable,
    predire_hybride,
    score_isolation,
    transformer,
)


def charger_flux(chemin: Path) -> pd.DataFrame:
    if chemin.suffix.lower() == ".parquet":
        df = pd.read_parquet(chemin)
    else:
        df = pd.read_csv(chemin)
    return nettoyer_dataframe(df, exiger_label=False)


def annoter(df: pd.DataFrame, bundle: dict) -> pd.DataFrame:
    colonnes = bundle["colonnes"]
    manquantes = [c for c in colonnes if c not in df.columns]
    if manquantes:
        raise ValueError(
            "Colonnes absentes du fichier : " + ", ".join(manquantes[:8])
        )

    etiquette = df["Label"].astype(str) if "Label" in df.columns else None
    X = df[colonnes]
    Z = transformer(bundle["scaler"], X)

    foret = bundle["random_forest"]
    proba = foret.predict_proba(X)
    classes = list(foret.classes_)
    prediction = foret.predict(X)
    confiance = proba.max(axis=1)
    index_normal = classes.index(bundle["label_normal"])
    score_rf = 1 - proba[:, index_normal]

    score_if = score_isolation(bundle["isolation_forest"], Z)
    score_ae = erreur_reconstruction(bundle["autoencodeur"], Z)
    hybride = predire_hybride(
        prediction,
        score_if,
        score_ae,
        bundle["seuil_if"],
        bundle["seuil_ae"],
        bundle["label_normal"],
    )

    detail = erreurs_par_variable(bundle["autoencodeur"], Z)
    variables_ae = detail.apply(lambda ligne: ", ".join(ligne.nlargest(3).index), axis=1)
    principales = bundle["importances"].head(5).index.tolist()

    resultat = pd.DataFrame(
        {
            "prediction_random_forest": prediction,
            "confiance_random_forest": confiance.round(3),
            "score_attaque_random_forest": score_rf.round(3),
            "score_isolation_forest": score_if.round(3),
            "erreur_autoencodeur": score_ae.round(3),
            "decision_hybride": hybride,
            "variables_rf_globales": ", ".join(principales),
            "variables_ae_les_plus_ecartees": variables_ae.to_numpy(),
        }
    )
    if etiquette is not None:
        resultat.insert(0, "etiquette_reelle", etiquette.to_numpy())
    return resultat


def main() -> None:
    analyseur = argparse.ArgumentParser(description="Prototype de détection sur de nouveaux flux.")
    analyseur.add_argument("--fichier", default=str(config.FICHIER_EXEMPLE))
    analyseur.add_argument(
        "--sortie",
        default=str(config.DOSSIER_RAPPORTS / "prototype_predictions.csv"),
    )
    args = analyseur.parse_args()

    if not config.FICHIER_MODELE.exists():
        raise FileNotFoundError(
            "Le modèle n'est pas encore enregistré. Lancez d'abord scripts/run_pipeline.py."
        )

    bundle = joblib.load(config.FICHIER_MODELE)
    flux = charger_flux(Path(args.fichier))
    resultat = annoter(flux, bundle)
    sortie = Path(args.sortie)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    resultat.to_csv(sortie, index=False)
    print(resultat.to_string(index=False))
    print("\nFichier écrit :", sortie)
    print(
        "Les variables RF sont une importance globale du modèle, "
        "pas une cause de l'attaque. Les variables de l'autoencodeur "
        "sont celles dont la reconstruction s'écarte le plus sur cette ligne."
    )


if __name__ == "__main__":
    main()
