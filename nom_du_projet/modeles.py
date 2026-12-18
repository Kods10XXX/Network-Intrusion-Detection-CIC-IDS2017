"""Random Forest, Isolation Forest, autoencodeur et règle hybride.

L'autoencodeur est un réseau de neurones qui apprend à reconstruire
le trafic normal. Il est entraîné avec scikit-learn (MLPRegressor)
plutôt qu'avec TensorFlow : la machine du projet n'a pas TensorFlow,
et une couche cachée étroite suffit à calculer une erreur de
reconstruction. L'idée reste la même.

Aucun seuil n'est choisi sur le jeu de test.
"""

from __future__ import annotations

import time

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler

from nom_du_projet import config
from nom_du_projet.utils import echantillon_stratifie, est_benign


def _chronometrer(fonction):
    debut = time.perf_counter()
    resultat = fonction()
    return resultat, time.perf_counter() - debut


def entrainer_random_forest(
    X_train: pd.DataFrame, y_train: pd.Series
) -> tuple[RandomForestClassifier, float, int]:
    X_fit, y_fit = echantillon_stratifie(
        X_train,
        y_train,
        config.RF_MAX_PAR_CLASSE,
        config.GRAINE,
    )

    modele = RandomForestClassifier(
        n_estimators=config.RF_ARBRES,
        max_depth=config.RF_PROFONDEUR,
        min_samples_leaf=5,
        class_weight="balanced_subsample",
        n_jobs=2,
        random_state=config.GRAINE,
    )
    _, duree = _chronometrer(lambda: modele.fit(X_fit, y_fit))
    return modele, duree, len(X_fit)


def entrainer_isolation_forest(
    X_train: pd.DataFrame, y_train: pd.Series
) -> tuple[IsolationForest, float, int]:
    """Entraîné seulement sur le trafic normal, comme prévu."""
    X_normal = X_train.loc[est_benign(y_train)]
    if len(X_normal) > config.IF_MAX_BENIGN:
        X_normal = X_normal.sample(n=config.IF_MAX_BENIGN, random_state=config.GRAINE)

    modele = IsolationForest(
        n_estimators=config.IF_ARBRES,
        max_samples=256,
        contamination=0.01,
        n_jobs=2,
        random_state=config.GRAINE,
    )
    _, duree = _chronometrer(lambda: modele.fit(X_normal))
    return modele, duree, len(X_normal)


def entrainer_autoencodeur(
    X_train: pd.DataFrame, y_train: pd.Series
) -> tuple[MLPRegressor, float, int]:
    """Reconstruit le trafic normal. Une erreur élevée signale un écart."""
    X_normal = X_train.loc[est_benign(y_train)]
    if len(X_normal) > config.AE_MAX_BENIGN:
        X_normal = X_normal.sample(n=config.AE_MAX_BENIGN, random_state=config.GRAINE)

    modele = MLPRegressor(
        hidden_layer_sizes=config.AE_COUCHES,
        activation="relu",
        solver="adam",
        learning_rate_init=0.001,
        max_iter=config.AE_ITERATIONS,
        early_stopping=True,
        validation_fraction=0.1,
        n_iter_no_change=3,
        random_state=config.GRAINE,
    )
    _, duree = _chronometrer(lambda: modele.fit(X_normal, X_normal))
    return modele, duree, len(X_normal)


def score_isolation(modele: IsolationForest, X: pd.DataFrame) -> np.ndarray:
    """Plus le score est grand, plus le flux est inhabituel.

    decision_function de scikit-learn fait l'inverse : une valeur
    négative correspond à une anomalie. On change le signe.
    """
    return -modele.decision_function(X)


def erreur_reconstruction(modele: MLPRegressor, X: pd.DataFrame) -> np.ndarray:
    reconstruction = modele.predict(X)
    return np.mean((X.to_numpy() - reconstruction) ** 2, axis=1)


def erreurs_par_variable(modele: MLPRegressor, X: pd.DataFrame) -> pd.DataFrame:
    """Erreur absolue moyenne de chaque variable, dans l'espace standardisé."""
    reconstruction = modele.predict(X)
    erreurs = np.abs(X.to_numpy() - reconstruction)
    return pd.DataFrame(erreurs, columns=X.columns, index=X.index)


def ajuster_scaler(
    X_train: pd.DataFrame, y_train: pd.Series
) -> StandardScaler:
    """Le scaler ne voit que le trafic normal d'entraînement."""
    X_normal = X_train.loc[est_benign(y_train)]
    scaler = StandardScaler()
    scaler.fit(X_normal)
    return scaler


def transformer(scaler: StandardScaler, X: pd.DataFrame) -> pd.DataFrame:
    valeurs = scaler.transform(X)
    return pd.DataFrame(valeurs, columns=X.columns, index=X.index)


def seuil_quantile(scores_normaux: np.ndarray, fpr_cible: float) -> float:
    """Seuil qui laisse passer environ `fpr_cible` du trafic normal."""
    return float(np.quantile(scores_normaux, 1 - fpr_cible))


def predire_hybride(
    prediction_rf: np.ndarray,
    score_if: np.ndarray,
    score_ae: np.ndarray,
    seuil_if: float,
    seuil_ae: float,
    label_normal: str,
) -> np.ndarray:
    """Règle lisible, sans modèle supplémentaire.

    1. Si la forêt donne une classe d'attaque, on garde cette classe.
    2. Sinon, si l'Isolation Forest ou l'autoencodeur dépasse son seuil,
       on signale une anomalie non classée.
    3. Sinon, le flux est considéré comme normal.

    L'union des deux détecteurs augmente le rappel des attaques non
    vues et aussi le taux de faux positifs. Ce compromis est mesuré,
    pas caché.
    """
    prediction = np.asarray(prediction_rf).astype(object)
    anomalie = (score_if >= seuil_if) | (score_ae >= seuil_ae)
    normal_pour_rf = prediction == label_normal
    prediction = prediction.copy()
    prediction[normal_pour_rf & anomalie] = "Anomalie non classée"
    return prediction


def alerte_binaire(prediction_hybride: np.ndarray, label_normal: str) -> np.ndarray:
    return np.asarray(prediction_hybride) != label_normal
