"""Décision lisible à partir du modèle amélioré.

Le classifieur nomme une attaque déjà vue. Si les deux détecteurs
d'anomalies dépassent le seuil fixé sur le trafic normal de validation,
un flux que le classifieur a appelé Benign devient une alerte sans nom.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from nom_du_projet.data import nettoyer_dataframe
from nom_du_projet.modeles import erreur_reconstruction, score_isolation, transformer


def niveau_confiance(valeur: float) -> str:
    if valeur >= 0.85:
        return "élevée"
    if valeur >= 0.60:
        return "correcte"
    return "faible"


def phrase_decision(decision: str, confiance: float, label_normal: str) -> str:
    if decision == label_normal:
        if confiance >= 0.85:
            return "Ce flux ressemble au trafic normal déjà appris."
        return "Le modèle penche pour du trafic normal, avec une confiance limitée."
    if decision == "Anomalie non classée":
        return (
            "Alerte sans nom. Le flux s'écarte du trafic normal, "
            "sans correspondre à une attaque déjà apprise."
        )
    return (
        f"Attaque reconnue : {decision}. "
        "Cette classe faisait partie de l'entraînement."
    )


def decider(
    prediction: np.ndarray,
    score_if: np.ndarray,
    score_ae: np.ndarray,
    seuil_if: float,
    seuil_ae: float,
    label_normal: str,
) -> np.ndarray:
    decision = np.asarray(prediction).astype(object).copy()
    filet = (decision == label_normal) & (score_if >= seuil_if) & (score_ae >= seuil_ae)
    decision[filet] = "Anomalie non classée"
    return decision


def annoter(df: pd.DataFrame, bundle: dict) -> pd.DataFrame:
    colonnes = bundle["colonnes"]
    manquantes = [c for c in colonnes if c not in df.columns]
    if manquantes:
        raise ValueError(
            "Il manque des colonnes du jeu CIC-IDS2017 : " + ", ".join(manquantes[:6])
        )

    etiquette = df["Label"].astype(str) if "Label" in df.columns else None
    X = df[colonnes]
    Z = transformer(bundle["scaler"], X)
    classifieur = bundle["classifieur"]
    proba = classifieur.predict_proba(X)
    classes = list(classifieur.classes_)
    prediction = classifieur.predict(X)
    confiance = proba.max(axis=1)
    index_normal = classes.index(bundle["label_normal"])
    score_classe = 1 - proba[:, index_normal]
    score_if = score_isolation(bundle["isolation_forest"], Z)
    score_ae = erreur_reconstruction(bundle["autoencodeur"], Z)
    decision = decider(
        prediction,
        score_if,
        score_ae,
        bundle["seuil_if"],
        bundle["seuil_ae"],
        bundle["label_normal"],
    )

    resultat = pd.DataFrame(
        {
            "decision": decision,
            "phrase": [
                phrase_decision(d, c, bundle["label_normal"])
                for d, c in zip(decision, confiance)
            ],
            "confiance": np.round(confiance, 2),
            "confiance_mot": [niveau_confiance(float(c)) for c in confiance],
            "classe_proposee": prediction,
            "score_attaque": np.round(score_classe, 2),
            "score_isolation": np.round(score_if, 3),
            "erreur_reconstruction": np.round(score_ae, 3),
        }
    )
    if etiquette is not None:
        resultat.insert(0, "etiquette_fichier", etiquette.to_numpy())
    return resultat


def charger_tableau(chemin) -> pd.DataFrame:
    if str(chemin).lower().endswith(".parquet"):
        df = pd.read_parquet(chemin)
    else:
        df = pd.read_csv(chemin)
    return nettoyer_dataframe(df, exiger_label=False)
