"""Enchaîne préparation, modèles, évaluation et sauvegarde.

Les notebooks 01 et 02 restent la trace de l'exploration et du
nettoyage. Ce module reprend leurs règles et ajoute la modélisation.
"""

from __future__ import annotations

import time

import joblib
import numpy as np
import pandas as pd

from nom_du_projet import config
from nom_du_projet.data import (
    colonnes_explicatives,
    construire_echantillon,
    decouper,
    retirer_colonnes_constantes,
)
from nom_du_projet.evaluation import (
    ecrire_synthese,
    expliquer_shap,
    metriques_detection,
    metriques_multiclasse,
    rapport_texte,
    sauver_barres,
    sauver_comparaison,
    sauver_distribution_scores,
    sauver_matrice,
)
from nom_du_projet.modeles import (
    ajuster_scaler,
    alerte_binaire,
    entrainer_autoencodeur,
    entrainer_isolation_forest,
    entrainer_random_forest,
    erreur_reconstruction,
    erreurs_par_variable,
    predire_hybride,
    score_isolation,
    seuil_quantile,
    transformer,
)
from nom_du_projet.utils import assurer_dossiers, est_benign, famille_attaque, label_benign


def _xy(partie: pd.DataFrame, colonnes: list[str]) -> tuple[pd.DataFrame, pd.Series]:
    X = partie[colonnes].reset_index(drop=True)
    y = partie["Label"].astype(str).reset_index(drop=True)
    return X, y


def _borner(valeurs: np.ndarray, reference: np.ndarray) -> np.ndarray:
    bas = float(np.quantile(reference, 0.01))
    haut = float(np.quantile(reference, 0.99))
    if haut <= bas:
        haut = bas + 1.0
    return np.clip((valeurs - bas) / (haut - bas), 0, 1)


def executer(
    reconstruire: bool = False,
    avec_lofo: bool = True,
    avec_shap: bool = True,
) -> None:
    debut = time.perf_counter()
    assurer_dossiers(
        config.DOSSIER_MODELES,
        config.DOSSIER_FIGURES,
        config.DOSSIER_TABLEAUX,
        config.DONNEES_PREPAREES,
    )

    print("1. Préparation des données")
    df = construire_echantillon(force=reconstruire)
    label_normal = label_benign(df["Label"])
    parties = decouper(df)
    colonnes_brutes = colonnes_explicatives(df)
    colonnes = retirer_colonnes_constantes(parties["train"], [], colonnes_brutes)
    retirees = sorted(set(colonnes_brutes) - set(colonnes))
    print("Colonnes constantes retirées :", retirees or "aucune")

    X_train, y_train = _xy(parties["train"], colonnes)
    X_val, y_val = _xy(parties["val"], colonnes)
    X_test, y_test = _xy(parties["test"], colonnes)

    distribution = (
        df["Label"].value_counts().rename_axis("label").reset_index(name="effectif")
    )
    distribution["pourcentage"] = (distribution["effectif"] / len(df) * 100).round(2)
    distribution["famille"] = distribution["label"].map(famille_attaque)
    distribution.to_csv(
        config.DOSSIER_TABLEAUX / "distribution_echantillon.csv", index=False
    )
    sauver_barres(
        distribution.set_index("label")["effectif"],
        config.DOSSIER_FIGURES / "distribution_classes.png",
        "Répartition des classes dans l'échantillon de modélisation",
        "Nombre de flux",
    )

    print("2. Random Forest")
    foret, duree_rf, taille_rf = entrainer_random_forest(X_train, y_train)
    debut_pred = time.perf_counter()
    pred_rf = foret.predict(X_test)
    proba = foret.predict_proba(X_test)
    duree_pred_rf = time.perf_counter() - debut_pred
    index_normal = list(foret.classes_).index(label_normal)
    score_rf = 1 - proba[:, index_normal]

    print("3. Détecteurs d'anomalies, ajustés sur le trafic normal")
    scaler = ajuster_scaler(X_train, y_train)
    Z_train = transformer(scaler, X_train)
    Z_val = transformer(scaler, X_val)
    Z_test = transformer(scaler, X_test)

    iforest, duree_if, taille_if = entrainer_isolation_forest(Z_train, y_train)
    autoencodeur, duree_ae, taille_ae = entrainer_autoencodeur(Z_train, y_train)

    normaux_val = est_benign(y_val)
    score_if_val = score_isolation(iforest, Z_val.loc[normaux_val])
    score_ae_val = erreur_reconstruction(autoencodeur, Z_val.loc[normaux_val])
    seuil_if = seuil_quantile(score_if_val, config.FPR_CIBLE_VALIDATION)
    seuil_ae = seuil_quantile(score_ae_val, config.FPR_CIBLE_VALIDATION)

    debut_pred = time.perf_counter()
    score_if_test = score_isolation(iforest, Z_test)
    score_ae_test = erreur_reconstruction(autoencodeur, Z_test)
    duree_pred_anomalies = time.perf_counter() - debut_pred

    pred_hybride = predire_hybride(
        pred_rf, score_if_test, score_ae_test, seuil_if, seuil_ae, label_normal
    )

    print("4. Évaluation")
    lignes = []
    met_rf = metriques_multiclasse(y_test, pred_rf)
    met_rf.update(metriques_detection(y_test, pred_rf != label_normal, score_rf))
    met_rf.update(
        {
            "modele": "Random Forest",
            "temps_entrainement_s": round(duree_rf, 2),
            "temps_prediction_s": round(duree_pred_rf, 2),
        }
    )
    lignes.append(met_rf)

    alerte_if = score_if_test >= seuil_if
    met_if = metriques_detection(y_test, alerte_if, score_if_test)
    met_if.update(
        {
            "modele": "Isolation Forest",
            "temps_entrainement_s": round(duree_if, 2),
            "temps_prediction_s": round(duree_pred_anomalies, 2),
        }
    )
    lignes.append(met_if)

    alerte_ae = score_ae_test >= seuil_ae
    met_ae = metriques_detection(y_test, alerte_ae, score_ae_test)
    met_ae.update(
        {
            "modele": "Autoencodeur",
            "temps_entrainement_s": round(duree_ae, 2),
            "temps_prediction_s": round(duree_pred_anomalies, 2),
        }
    )
    lignes.append(met_ae)

    score_hybride = (
        score_rf
        + _borner(score_if_test, score_if_val)
        + _borner(score_ae_test, score_ae_val)
    ) / 3
    alerte_hybride = alerte_binaire(pred_hybride, label_normal)
    met_h = metriques_multiclasse(y_test, pred_hybride)
    met_h.update(metriques_detection(y_test, alerte_hybride, score_hybride))
    met_h.update(
        {
            "modele": "Hybride",
            "temps_entrainement_s": round(duree_rf + duree_if + duree_ae, 2),
            "temps_prediction_s": round(duree_pred_rf + duree_pred_anomalies, 2),
        }
    )
    lignes.append(met_h)

    colonnes_ordre = [
        "modele",
        "accuracy",
        "precision_macro",
        "recall_macro",
        "f1_macro",
        "precision_attaque",
        "rappel_attaque",
        "f1_attaque",
        "fpr",
        "pr_auc",
        "temps_entrainement_s",
        "temps_prediction_s",
    ]
    comparatif = pd.DataFrame(lignes).reindex(columns=colonnes_ordre)
    comparatif.to_csv(config.DOSSIER_TABLEAUX / "comparaison_modeles.csv", index=False)
    sauver_comparaison(comparatif, config.DOSSIER_FIGURES / "comparaison_modeles.png")

    (config.DOSSIER_RAPPORTS / "rapport_random_forest.txt").write_text(
        rapport_texte(y_test, pred_rf), encoding="utf-8"
    )
    sauver_matrice(
        y_test,
        pred_rf,
        config.DOSSIER_FIGURES / "matrice_random_forest.png",
        "Matrice de confusion — Random Forest",
    )
    sauver_matrice(
        y_test,
        pred_hybride,
        config.DOSSIER_FIGURES / "matrice_hybride.png",
        "Matrice de confusion — système hybride",
    )

    importances = pd.Series(foret.feature_importances_, index=colonnes).sort_values(
        ascending=False
    )
    importances.rename("importance").reset_index().rename(
        columns={"index": "variable"}
    ).to_csv(config.DOSSIER_TABLEAUX / "importance_random_forest.csv", index=False)
    sauver_barres(
        importances.head(15),
        config.DOSSIER_FIGURES / "importance_random_forest.png",
        "Random Forest — 15 variables les plus utilisées",
        "Importance (impureté)",
    )

    masque_normal = est_benign(y_test).to_numpy()
    sauver_distribution_scores(
        score_if_test[masque_normal],
        score_if_test[~masque_normal],
        seuil_if,
        config.DOSSIER_FIGURES / "scores_isolation_forest.png",
        "Isolation Forest — scores sur le test",
    )
    sauver_distribution_scores(
        score_ae_test[masque_normal],
        score_ae_test[~masque_normal],
        seuil_ae,
        config.DOSSIER_FIGURES / "scores_autoencodeur.png",
        "Autoencodeur — erreur de reconstruction sur le test",
    )
    _expliquer_reconstruction(autoencodeur, Z_test, y_test)

    if avec_shap:
        print("5. SHAP")
        try:
            importance_shap = expliquer_shap(
                foret, X_test, config.DOSSIER_FIGURES / "shap_random_forest.png"
            )
        except Exception as erreur:
            print("SHAP interrompu :", erreur)
            importance_shap = None
        if importance_shap is not None:
            importance_shap.rename("amplitude_shap").reset_index().rename(
                columns={"index": "variable"}
            ).to_csv(config.DOSSIER_TABLEAUX / "shap_random_forest.csv", index=False)

    lofo = pd.DataFrame()
    if avec_lofo:
        print("6. Familles d'attaques non vues")
        lofo = experience_familles(
            df,
            colonnes,
            label_normal,
            scaler,
            iforest,
            autoencodeur,
            seuil_if,
            seuil_ae,
        )
        lofo.to_csv(config.DOSSIER_TABLEAUX / "leave_one_family_out.csv", index=False)
        if not lofo.empty:
            sauver_barres(
                lofo.set_index("famille")["rappel_hybride"],
                config.DOSSIER_FIGURES / "lofo_rappel_hybride.png",
                "Part de la famille non vue signalée par le système hybride",
                "Rappel de l'alerte",
            )

    joblib.dump(
        {
            "random_forest": foret,
            "isolation_forest": iforest,
            "autoencodeur": autoencodeur,
            "scaler": scaler,
            "colonnes": colonnes,
            "seuil_if": seuil_if,
            "seuil_ae": seuil_ae,
            "label_normal": label_normal,
            "importances": importances,
        },
        config.FICHIER_MODELE,
        compress=3,
    )
    _ecrire_exemple(X_test, y_test)

    notes = {
        "texte_echantillon": (
            f"{len(df)} flux après nettoyage, suppression des doublons "
            f"et des conflits d'étiquettes. Toutes les attaques lues dans "
            f"les fichiers sont conservées. Le trafic Benign est limité à "
            f"{config.CIBLE_BENIGN} flux pour tenir en mémoire. "
            "Répartition des splits : "
            + ", ".join(
                f"{nom}={int((df['split'] == nom).sum())}"
                for nom in ("train", "val", "test")
            )
            + ". Le macro-F1 du hybride compte « Anomalie non classée » "
            "comme un nom de classe inexact : le rappel et le taux de "
            "faux positifs décrivent mieux l'alerte."
        ),
        "duree_rf": duree_rf,
        "duree_if": duree_if,
        "duree_ae": duree_ae,
        "taille_rf": taille_rf,
        "taille_if": taille_if,
        "taille_ae": taille_ae,
        "colonnes_retirees": ", ".join(retirees) if retirees else "aucune",
    }
    ecrire_synthese(
        distribution,
        comparatif.round(4),
        lofo.round(4) if not lofo.empty else lofo,
        notes,
        config.DOSSIER_RAPPORTS / "synthese_resultats.md",
    )
    print(f"Terminé en {time.perf_counter() - debut:.0f} s")
    print(comparatif.round(3).to_string(index=False))


def _expliquer_reconstruction(autoencodeur, Z_test: pd.DataFrame, y_test: pd.Series) -> None:
    prises = Z_test
    y_pris = y_test
    if len(prises) > 8000:
        prises = Z_test.sample(n=8000, random_state=config.GRAINE)
        y_pris = y_test.loc[prises.index]
    detail = erreurs_par_variable(autoencodeur, prises)
    normal = est_benign(y_pris).to_numpy()
    resume = pd.DataFrame(
        {
            "erreur_benign": detail.to_numpy()[normal].mean(axis=0),
            "erreur_attaque": detail.to_numpy()[~normal].mean(axis=0),
        },
        index=detail.columns,
    )
    resume["ecart"] = resume["erreur_attaque"] - resume["erreur_benign"]
    resume = resume.sort_values("ecart", ascending=False)
    resume.reset_index().rename(columns={"index": "variable"}).to_csv(
        config.DOSSIER_TABLEAUX / "erreur_reconstruction_par_variable.csv",
        index=False,
    )
    sauver_barres(
        resume["ecart"].head(15),
        config.DOSSIER_FIGURES / "erreur_reconstruction_variables.png",
        "Autoencodeur — écart de reconstruction attaque moins normal",
        "Écart d'erreur absolue, variables standardisées",
    )


def experience_familles(
    df, colonnes, label_normal, scaler, iforest, autoencodeur, seuil_if, seuil_ae
) -> pd.DataFrame:
    """Retire une famille entière de l'entraînement supervisé."""
    travail = df.copy()
    travail["famille"] = travail["Label"].map(famille_attaque)
    effectifs = travail.loc[travail["famille"] != "Benign", "famille"].value_counts()
    familles = [
        nom for nom, effectif in effectifs.items() if effectif >= config.EFFECTIF_MIN_FAMILLE
    ]
    print("Familles testées :", familles)
    ignorees = [nom for nom in effectifs.index if nom not in familles]
    print("Familles laissées de côté, effectif trop faible :", ignorees or "aucune")

    benign_test = travail[(travail["split"] == "test") & est_benign(travail["Label"])]
    Z_benign_test = transformer(scaler, benign_test[colonnes])
    score_if_benign = score_isolation(iforest, Z_benign_test)
    score_ae_benign = erreur_reconstruction(autoencodeur, Z_benign_test)

    resultats = []
    for famille in familles:
        print(f"  Famille tenue à l'écart : {famille}")
        train = travail[(travail["split"] == "train") & (travail["famille"] != famille)]
        inconnu = travail[travail["famille"] == famille]
        X_fit, y_fit = _xy(train, colonnes)
        foret, _, _ = entrainer_random_forest(X_fit, y_fit)

        X_inc, _ = _xy(inconnu, colonnes)
        Z_inc = transformer(scaler, X_inc)
        pred = foret.predict(X_inc)
        s_if = score_isolation(iforest, Z_inc)
        s_ae = erreur_reconstruction(autoencodeur, Z_inc)
        hybride = predire_hybride(pred, s_if, s_ae, seuil_if, seuil_ae, label_normal)

        pred_norm = foret.predict(benign_test[colonnes])
        hybride_norm = predire_hybride(
            pred_norm,
            score_if_benign,
            score_ae_benign,
            seuil_if,
            seuil_ae,
            label_normal,
        )
        comptes = pd.Series(pred).value_counts()
        resultats.append(
            {
                "famille": famille,
                "effectif_teste": int(len(inconnu)),
                "rappel_random_forest": float((pred != label_normal).mean()),
                "rappel_isolation_forest": float((s_if >= seuil_if).mean()),
                "rappel_autoencodeur": float((s_ae >= seuil_ae).mean()),
                "rappel_hybride": float((hybride != label_normal).mean()),
                "fpr_hybride_sur_benign_test": float((hybride_norm != label_normal).mean()),
                "classe_rf_la_plus_proposee": str(comptes.index[0]),
                "part_de_cette_classe": float(comptes.iloc[0] / len(pred)),
            }
        )
    return pd.DataFrame(resultats)


def _ecrire_exemple(X_test: pd.DataFrame, y_test: pd.Series) -> None:
    """Quelques flux réels du test, pour le prototype. Rien n'est inventé."""
    index = []
    for _, index_classe in y_test.groupby(y_test).groups.items():
        index.extend(list(index_classe)[:1])
    index = index[:12]
    exemple = X_test.loc[index].copy()
    exemple.insert(0, "Label", y_test.loc[index].to_numpy())
    exemple.to_csv(config.FICHIER_EXEMPLE, index=False)
