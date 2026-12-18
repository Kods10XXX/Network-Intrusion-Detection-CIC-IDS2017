"""Compare des règles sur la validation, puis mesure une seule fois le test.

Le jeu de test ne sert pas à choisir le seuil. Critère fixé à l'avance :
parmi les règles dont le taux de faux positifs en validation reste
inférieur ou égal à 5,5 %, on garde celle qui a le meilleur rappel
d'attaque. À rappel égal, on garde le plus petit taux de faux positifs.
"""

from __future__ import annotations

import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from nom_du_projet import config
from nom_du_projet.data import colonnes_explicatives, construire_echantillon, decouper, retirer_colonnes_constantes
from nom_du_projet.evaluation import metriques_detection, metriques_multiclasse
from nom_du_projet.modeles import erreur_reconstruction, score_isolation, transformer
from nom_du_projet.utils import echantillon_stratifie, est_benign


def _xy(partie, colonnes):
    return (
        partie[colonnes].reset_index(drop=True),
        partie["Label"].astype(str).reset_index(drop=True),
    )


def quantiles(scores, niveaux):
    return {niveau: float(np.quantile(scores, niveau)) for niveau in niveaux}


def appliquer(pred, conf, score_rf, s_if, s_ae, regle, normal):
    pred = np.asarray(pred).astype(object).copy()
    nomme = pred != normal
    if regle["confiance_min"] > 0:
        nomme = nomme & (conf >= regle["confiance_min"])
    anomalie = np.zeros(len(pred), dtype=bool)
    if regle["utiliser_ae"]:
        anomalie |= s_ae >= regle["seuil_ae"]
    if regle["utiliser_if"]:
        anomalie |= s_if >= regle["seuil_if"]
    if regle["utiliser_score"]:
        anomalie |= score_rf >= regle["seuil_score"]
    if regle["accord"]:
        anomalie = (s_ae >= regle["seuil_ae"]) & (s_if >= regle["seuil_if"])
        if regle["utiliser_score"]:
            anomalie |= score_rf >= regle["seuil_score"]
    decision = pred.copy()
    decision[~nomme] = normal
    reprendre = (decision == normal) & anomalie
    decision[reprendre] = "Anomalie non classée"
    # Un nom d'attaque peu sûr devient une alerte sans nom, pas un Benign.
    incertain = (np.asarray(pred) != normal) & ~nomme
    decision[incertain] = "Anomalie non classée"
    return decision


def ligne(nom, y, decision):
    alerte = decision != "Benign"
    # Le libellé normal du jeu est Benign. Une décision Benign n'alerte pas.
    met = metriques_detection(y, alerte)
    multi = metriques_multiclasse(y, decision)
    met["f1_macro"] = multi["f1_macro"]
    met["regle"] = nom
    return met


def main():
    bundle = joblib.load(config.FICHIER_MODELE)
    df = construire_echantillon()
    parties = decouper(df)
    colonnes = bundle["colonnes"]
    normal = bundle["label_normal"]
    X_train, y_train = _xy(parties["train"], colonnes)
    X_val, y_val = _xy(parties["val"], colonnes)
    X_test, y_test = _xy(parties["test"], colonnes)

    foret = bundle["random_forest"]
    scaler = bundle["scaler"]
    iforest = bundle["isolation_forest"]
    autoencodeur = bundle["autoencodeur"]

    def scores(X):
        proba = foret.predict_proba(X)
        classes = list(foret.classes_)
        pred = foret.predict(X)
        conf = proba.max(axis=1)
        score_rf = 1 - proba[:, classes.index(normal)]
        Z = transformer(scaler, X)
        return pred, conf, score_rf, score_isolation(iforest, Z), erreur_reconstruction(autoencodeur, Z)

    print("Scores forêt + détecteurs")
    val = scores(X_val)
    test = scores(X_test)
    benign_val = est_benign(y_val).to_numpy()
    q_ae = quantiles(val[4][benign_val], (0.90, 0.95, 0.97, 0.99))
    q_if = quantiles(val[3][benign_val], (0.90, 0.95, 0.97, 0.99))
    q_rf = quantiles(val[2][benign_val], (0.90, 0.95, 0.97, 0.99))

    regles = {
        "actuelle_ou": {
            "utiliser_ae": True, "utiliser_if": True, "utiliser_score": False, "accord": False,
            "seuil_ae": q_ae[0.95], "seuil_if": q_if[0.95], "seuil_score": 1.1, "confiance_min": 0.0,
        }
    }
    for niveau in (0.90, 0.95, 0.97, 0.99):
        base = {
            "seuil_ae": q_ae[niveau], "seuil_if": q_if[niveau], "seuil_score": q_rf[niveau],
            "accord": False, "confiance_min": 0.0,
        }
        regles[f"ae_{int(niveau*100)}"] = {**base, "utiliser_ae": True, "utiliser_if": False, "utiliser_score": False}
        regles[f"ae_ou_score_{int(niveau*100)}"] = {**base, "utiliser_ae": True, "utiliser_if": False, "utiliser_score": True}
        regles[f"accord_{int(niveau*100)}"] = {**base, "utiliser_ae": True, "utiliser_if": True, "utiliser_score": False, "accord": True}
        regles[f"accord_ou_score_{int(niveau*100)}"] = {**base, "utiliser_ae": True, "utiliser_if": True, "utiliser_score": True, "accord": True}
    regles["ae95_confiance40"] = {
        **regles["ae_95"], "confiance_min": 0.40,
    }
    regles["ae_ou_score95_confiance40"] = {
        **regles["ae_ou_score_95"], "confiance_min": 0.40,
    }

    print("\nValidation")
    bilan = []
    decisions_val = {}
    for nom, regle in regles.items():
        decision = appliquer(*val, regle, normal)
        decisions_val[nom] = decision
        met = ligne(nom, y_val, decision)
        bilan.append(met)
        print(
            f"{nom:28} rappel={met['rappel_attaque']:.4f} fpr={met['fpr']:.4f} "
            f"f1_att={met['f1_attaque']:.4f} macro={met['f1_macro']:.4f}"
        )

    admissibles = [m for m in bilan if m["fpr"] <= 0.055]
    admissibles.sort(key=lambda m: (-m["rappel_attaque"], m["fpr"]))
    choisi = admissibles[0]["regle"] if admissibles else max(bilan, key=lambda m: m["rappel_attaque"])["regle"]
    print("\nRègle retenue sur la validation :", choisi)

    print("\nTest, une seule fois")
    for nom in ("actuelle_ou", choisi):
        decision = appliquer(*test, regles[nom], normal)
        met = ligne(nom, y_test, decision)
        print(
            f"{nom:28} rappel={met['rappel_attaque']:.4f} fpr={met['fpr']:.4f} "
            f"f1_att={met['f1_attaque']:.4f} macro={met['f1_macro']:.4f}"
        )

    print("\nHistGradientBoosting sur l'échantillon stratifié")
    X_fit, y_fit = echantillon_stratifie(X_train, y_train, config.RF_MAX_PAR_CLASSE, config.GRAINE)
    hgb = HistGradientBoostingClassifier(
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
    hgb.fit(X_fit, y_fit)
    for nom_partie, X, y in (("val", X_val, y_val), ("test", X_test, y_test)):
        pred = hgb.predict(X)
        proba = hgb.predict_proba(X)
        classes = list(hgb.classes_)
        alerte = pred != normal
        met = metriques_detection(y, alerte, 1 - proba[:, classes.index(normal)])
        multi = metriques_multiclasse(y, pred)
        print(
            f"hgb {nom_partie:4} rappel={met['rappel_attaque']:.4f} fpr={met['fpr']:.4f} "
            f"macro={multi['f1_macro']:.4f} pr_auc={met['pr_auc']:.4f}"
        )

    joblib.dump(
        {"regle": choisi, "parametres": regles[choisi], "hgb_classes": list(hgb.classes_)},
        RACINE / "reports" / "soutenance" / "regle_candidate.joblib",
    )
    # Le modèle boosté n'est gardé que si la validation est meilleure que la forêt.
    val_hgb = hgb.predict(X_val)
    fpr_hgb = float(est_benign(y_val).to_numpy()[val_hgb != normal].mean()) if False else None
    met_hgb = metriques_detection(y_val, val_hgb != normal)
    met_rf = metriques_detection(y_val, val[0] != normal)
    print(
        f"\nForêt validation rappel={met_rf['rappel_attaque']:.4f} fpr={met_rf['fpr']:.4f}"
    )
    print(
        f"HGB validation   rappel={met_hgb['rappel_attaque']:.4f} fpr={met_hgb['fpr']:.4f}"
    )
    if met_hgb["rappel_attaque"] >= met_rf["rappel_attaque"] - 0.002 and met_hgb["fpr"] <= met_rf["fpr"] + 0.01:
        joblib.dump(hgb, RACINE / "models" / "boosting_candidat.joblib", compress=3)
        print("Boosting conservé pour un essai d'interface.")
    else:
        print("Boosting non retenu : pas mieux que la forêt sur la validation.")


if __name__ == "__main__":
    main()
