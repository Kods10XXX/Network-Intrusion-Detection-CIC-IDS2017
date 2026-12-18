"""Métriques, tableaux et graphiques.

Les explications SHAP et les erreurs de reconstruction décrivent
ce que le modèle utilise. Elles ne prouvent pas qu'une variable
cause une attaque.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)

from nom_du_projet import config
from nom_du_projet.utils import assurer_dossiers, est_benign

sns.set_theme(style="whitegrid")


def tableau_markdown(df: pd.DataFrame) -> str:
    if df.empty:
        return "_Aucun résultat._"
    colonnes = list(df.columns)
    entete = "| " + " | ".join(colonnes) + " |"
    separation = "| " + " | ".join("---" for _ in colonnes) + " |"
    lignes = []
    for _, ligne in df.iterrows():
        cellules = []
        for valeur in ligne.tolist():
            if isinstance(valeur, float):
                cellules.append("—" if pd.isna(valeur) else f"{valeur:.4f}")
            else:
                cellules.append(str(valeur))
        lignes.append("| " + " | ".join(cellules) + " |")
    return "\n".join([entete, separation, *lignes])


def _binaire(y: pd.Series) -> np.ndarray:
    return (~est_benign(y)).astype(int).to_numpy()


def taux_faux_positifs(y_vrai: pd.Series, alerte: np.ndarray) -> float:
    normaux = est_benign(y_vrai).to_numpy()
    if normaux.sum() == 0:
        return float("nan")
    return float(np.asarray(alerte)[normaux].mean())


def metriques_multiclasse(y_vrai: pd.Series, y_pred: np.ndarray) -> dict:
    return {
        "accuracy": float(accuracy_score(y_vrai, y_pred)),
        "precision_macro": float(
            precision_score(y_vrai, y_pred, average="macro", zero_division=0)
        ),
        "recall_macro": float(
            recall_score(y_vrai, y_pred, average="macro", zero_division=0)
        ),
        "f1_macro": float(f1_score(y_vrai, y_pred, average="macro", zero_division=0)),
        "f1_weighted": float(
            f1_score(y_vrai, y_pred, average="weighted", zero_division=0)
        ),
    }


def metriques_detection(y_vrai, alerte, score=None) -> dict:
    vrai = _binaire(y_vrai)
    pred = np.asarray(alerte).astype(int)
    resultat = {
        "precision_attaque": float(precision_score(vrai, pred, zero_division=0)),
        "rappel_attaque": float(recall_score(vrai, pred, zero_division=0)),
        "f1_attaque": float(f1_score(vrai, pred, zero_division=0)),
        "fpr": taux_faux_positifs(y_vrai, pred),
    }
    if score is not None:
        resultat["pr_auc"] = float(average_precision_score(vrai, score))
    return resultat


def rapport_texte(y_vrai, y_pred) -> str:
    return classification_report(y_vrai, y_pred, zero_division=0)


def sauver_matrice(y_vrai, y_pred, chemin, titre: str) -> None:
    labels = sorted(set(map(str, y_vrai)) | set(map(str, y_pred)))
    matrice = confusion_matrix(y_vrai, y_pred, labels=labels)
    fig, ax = plt.subplots(figsize=(12, 10))
    sns.heatmap(
        matrice,
        annot=True,
        fmt="d",
        cmap="Blues",
        xticklabels=labels,
        yticklabels=labels,
        ax=ax,
        cbar=False,
    )
    ax.set_xlabel("Prédiction")
    ax.set_ylabel("Étiquette réelle")
    ax.set_title(titre)
    plt.xticks(rotation=45, ha="right")
    plt.yticks(rotation=0)
    fig.tight_layout()
    fig.savefig(chemin, dpi=120)
    plt.close(fig)


def sauver_barres(serie: pd.Series, chemin, titre: str, xlabel: str) -> None:
    fig, ax = plt.subplots(figsize=(10, 6))
    serie = serie.sort_values(ascending=True)
    ax.barh(serie.index.astype(str), serie.values, color="#2c7fb8")
    ax.set_title(titre)
    ax.set_xlabel(xlabel)
    fig.tight_layout()
    fig.savefig(chemin, dpi=120)
    plt.close(fig)


def sauver_distribution_scores(scores_normaux, scores_attaques, seuil, chemin, titre: str) -> None:
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.hist(scores_normaux, bins=40, density=True, alpha=0.7, label="Benign")
    ax.hist(scores_attaques, bins=40, density=True, alpha=0.7, label="Attaques")
    ax.axvline(seuil, color="black", linestyle="--", label="Seuil de validation")
    ax.set_title(titre)
    ax.set_xlabel("Score (plus élevé = plus inhabituel)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(chemin, dpi=120)
    plt.close(fig)


def sauver_comparaison(tableau: pd.DataFrame, chemin) -> None:
    colonnes = [c for c in ["f1_macro", "rappel_attaque", "fpr", "pr_auc"] if c in tableau.columns]
    fig, ax = plt.subplots(figsize=(9, 5))
    tableau.set_index("modele")[colonnes].plot(kind="bar", ax=ax)
    ax.set_title("Comparaison des modèles sur le jeu de test")
    ax.set_xlabel("")
    ax.set_ylim(0, 1)
    ax.legend(loc="best")
    plt.xticks(rotation=20, ha="right")
    fig.tight_layout()
    fig.savefig(chemin, dpi=120)
    plt.close(fig)


def expliquer_shap(modele, X_test: pd.DataFrame, chemin_figure):
    """Importance locale moyenne. Ce n'est pas une preuve causale."""
    try:
        import shap
    except ImportError:
        print("SHAP n'est pas installé : l'importance de la forêt est conservée.")
        return None

    prises = X_test.sample(n=min(80, len(X_test)), random_state=config.GRAINE)
    explainer = shap.TreeExplainer(modele)
    valeurs = explainer.shap_values(prises, check_additivity=False)
    if isinstance(valeurs, list):
        amplitude = np.mean([np.abs(v) for v in valeurs], axis=0)
    else:
        valeurs = np.asarray(valeurs)
        if valeurs.ndim == 3:
            amplitude = np.mean(np.abs(valeurs), axis=(0, 2))
        else:
            amplitude = np.mean(np.abs(valeurs), axis=0)

    importance = pd.Series(amplitude, index=prises.columns).sort_values(ascending=False)
    sauver_barres(
        importance.head(15),
        chemin_figure,
        "SHAP — amplitude moyenne sur un échantillon de test",
        "Amplitude SHAP moyenne",
    )
    return importance


def ecrire_synthese(distribution, comparatif, lofo, notes, chemin) -> None:
    assurer_dossiers(chemin.parent)
    texte = f"""# Synthèse des résultats

Ce document est produit par le script d'évaluation. Les nombres viennent
des tableaux de `reports/tables` et ne sont pas saisis à la main.

## Échantillon réellement utilisé

{notes["texte_echantillon"]}

{tableau_markdown(distribution)}

## Comparaison sur le jeu de test

Le jeu de test n'a servi ni à l'entraînement, ni au choix des seuils,
ni au réglage des hyperparamètres.

{tableau_markdown(comparatif)}

## Attaques non vues (Leave-One-Attack-Family-Out)

La famille testée est absente de l'entraînement de la forêt aléatoire.
Les détecteurs d'anomalies restent entraînés sur le trafic Benign.
Une alerte ne signifie pas que le nom de l'attaque a été reconnu, ni
qu'une véritable attaque zero-day hors de ce jeu serait détectée.

{tableau_markdown(lofo)}

## Lecture prudente

- La forêt aléatoire reconnaît des classes vues pendant l'entraînement.
  Elle ne dispose pas d'une classe « attaque inconnue ».
- L'Isolation Forest et l'autoencodeur signalent un écart au trafic
  normal. Ils ne nomment pas l'attaque.
- Les valeurs SHAP et les erreurs de reconstruction montrent quelles
  variables pèsent dans le calcul. Elles n'établissent pas un lien de
  cause à effet.
- L'expérience sur une famille retirée est une simulation. Les autres
  familles, parfois proches, restent visibles à l'entraînement.
- L'accuracy dépend de la part de trafic normal dans l'échantillon.
  Le rappel, le macro-F1, le taux de faux positifs et la PR-AUC sont
  les indicateurs à citer en priorité.
- Temps d'entraînement Random Forest : {notes["duree_rf"]:.1f} s sur {notes["taille_rf"]} flux.
- Temps d'entraînement Isolation Forest : {notes["duree_if"]:.1f} s sur {notes["taille_if"]} flux normaux.
- Temps d'entraînement autoencodeur : {notes["duree_ae"]:.1f} s sur {notes["taille_ae"]} flux normaux.
- Colonnes constantes retirées : {notes["colonnes_retirees"]}.
"""
    chemin.write_text(texte, encoding="utf-8")
