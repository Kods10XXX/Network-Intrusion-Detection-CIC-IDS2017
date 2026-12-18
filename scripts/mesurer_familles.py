"""Mesure, famille par famille, ce que le boosting et les détecteurs voient.

Les seuils d'anomalie sont ceux du quantile 97 % du Benign de validation.
Ils ne sont pas recalculés sur la famille retirée.
"""

from __future__ import annotations

import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from nom_du_projet import config
from nom_du_projet.data import construire_echantillon, decouper
from nom_du_projet.modeles import erreur_reconstruction, score_isolation, transformer
from nom_du_projet.utils import echantillon_stratifie, est_benign, famille_attaque

SEUIL_AE = 1.800659880638122
SEUIL_IF = -0.07277862674391647


def hgb_neuf():
    return HistGradientBoostingClassifier(
        max_depth=8,
        max_iter=120,
        learning_rate=0.08,
        l2_regularization=0.1,
        early_stopping=True,
        validation_fraction=0.1,
        n_iter_no_change=8,
        class_weight="balanced",
        random_state=config.GRAINE,
    )


def main():
    bundle = joblib.load(config.FICHIER_MODELE)
    df = construire_echantillon()
    df["famille"] = df["Label"].map(famille_attaque)
    colonnes = bundle["colonnes"]
    normal = bundle["label_normal"]
    travail = df[df["split"].isin(["train", "test"])].copy()
    benign_test = df[(df["split"] == "test") & est_benign(df["Label"])]
    Z_ben = transformer(bundle["scaler"], benign_test[colonnes])
    ae_ben = erreur_reconstruction(bundle["autoencodeur"], Z_ben)
    if_ben = score_isolation(bundle["isolation_forest"], Z_ben)
    print(
        "FPR des deux détecteurs ensemble, Benign de test :",
        f"{float(((ae_ben >= SEUIL_AE) & (if_ben >= SEUIL_IF)).mean()):.4f}",
    )

    familles = [
        nom
        for nom, n in df.loc[df["famille"] != "Benign", "famille"].value_counts().items()
        if n >= config.EFFECTIF_MIN_FAMILLE
    ]
    lignes = []
    for famille in familles:
        print("Famille", famille, flush=True)
        inconnu = df[df["famille"] == famille]
        Z = transformer(bundle["scaler"], inconnu[colonnes])
        ae = erreur_reconstruction(bundle["autoencodeur"], Z)
        isolement = score_isolation(bundle["isolation_forest"], Z)
        train = df[(df["split"] == "train") & (df["famille"] != famille)]
        X = train[colonnes]
        y = train["Label"].astype(str)
        X_fit, y_fit = echantillon_stratifie(X, y, config.RF_MAX_PAR_CLASSE, config.GRAINE)
        modele = hgb_neuf()
        modele.fit(X_fit, y_fit)
        pred = modele.predict(inconnu[colonnes])
        lignes.append(
            {
                "famille": famille,
                "effectif": len(inconnu),
                "rappel_boosting": float((pred != normal).mean()),
                "rappel_ae": float((ae >= SEUIL_AE).mean()),
                "rappel_if": float((isolement >= SEUIL_IF).mean()),
                "rappel_accord": float(((ae >= SEUIL_AE) & (isolement >= SEUIL_IF)).mean()),
                "nom_propose": pd.Series(pred).value_counts().index[0],
            }
        )
    tableau = pd.DataFrame(lignes)
    print(tableau.to_string(index=False))
    tableau.to_csv(RACINE / "reports" / "soutenance" / "lofo_boosting.csv", index=False)


if __name__ == "__main__":
    main()
