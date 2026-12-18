"""Enregistre le classifieur retenu et mesure une fois le jeu de test.

Le boosting a été choisi sur la validation : meilleur rappel et moins de
faux positifs que la forêt. Les seuils des détecteurs sont le quantile 97 %
du Benign de validation. Le test n'a pas servi à les choisir.
"""

from __future__ import annotations

import sys
from pathlib import Path

import joblib

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from nom_du_projet import config
from nom_du_projet.data import construire_echantillon, decouper
from nom_du_projet.decision import decider
from nom_du_projet.evaluation import metriques_detection, metriques_multiclasse
from nom_du_projet.modeles import erreur_reconstruction, score_isolation, transformer

SEUIL_AE = 1.8006598806381226
SEUIL_IF = -0.07277862674391647


def main() -> None:
    ancien = joblib.load(config.FICHIER_MODELE)
    classifieur = joblib.load(config.DOSSIER_MODELES / "boosting_candidat.joblib")
    df = construire_echantillon()
    test = decouper(df)["test"]
    colonnes = ancien["colonnes"]
    normal = ancien["label_normal"]
    X = test[colonnes].reset_index(drop=True)
    y = test["Label"].astype(str).reset_index(drop=True)
    prediction = classifieur.predict(X)
    Z = transformer(ancien["scaler"], X)
    decision = decider(
        prediction,
        score_isolation(ancien["isolation_forest"], Z),
        erreur_reconstruction(ancien["autoencodeur"], Z),
        SEUIL_IF,
        SEUIL_AE,
        normal,
    )
    alerte = decision != normal
    detection = metriques_detection(y, alerte)
    multi = metriques_multiclasse(y, decision)
    resume = {
        "rappel_attaque": round(detection["rappel_attaque"], 4),
        "fpr": round(detection["fpr"], 4),
        "f1_attaque": round(detection["f1_attaque"], 4),
        "f1_macro": round(multi["f1_macro"], 4),
    }
    print(resume)
    bundle = {
        "classifieur": classifieur,
        "nom_classifieur": "HistGradientBoosting",
        "isolation_forest": ancien["isolation_forest"],
        "autoencodeur": ancien["autoencodeur"],
        "scaler": ancien["scaler"],
        "colonnes": colonnes,
        "seuil_if": SEUIL_IF,
        "seuil_ae": SEUIL_AE,
        "label_normal": normal,
        "resume": resume,
    }
    joblib.dump(bundle, config.FICHIER_MODELE_AMELIORE, compress=3)
    print(config.FICHIER_MODELE_AMELIORE)


if __name__ == "__main__":
    main()
