"""Petites fonctions partagées."""

import json
from pathlib import Path

import numpy as np
import pandas as pd


def assurer_dossiers(*dossiers: Path) -> None:
    for dossier in dossiers:
        dossier.mkdir(parents=True, exist_ok=True)


def enregistrer_json(contenu: dict, chemin: Path) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(
        json.dumps(contenu, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def lire_json(chemin: Path) -> dict:
    return json.loads(chemin.read_text(encoding="utf-8"))


def est_benign(etiquettes: pd.Series) -> pd.Series:
    return etiquettes.astype(str).str.strip().str.lower().eq("benign")


def label_benign(etiquettes: pd.Series) -> str:
    """Retrouve l'orthographe exacte utilisée dans les données."""
    masque = est_benign(etiquettes)
    if not masque.any():
        raise ValueError("Aucune étiquette Benign trouvée.")
    return str(etiquettes.loc[masque].iloc[0])


def famille_attaque(etiquette: str) -> str:
    """Regroupe les étiquettes fines en familles d'attaques.

    Heartbleed reste à part : ce n'est pas une attaque DoS au sens
    des étiquettes DoS Hulk, GoldenEye, Slowloris et Slowhttptest.
    """
    nom = str(etiquette).strip()
    if nom.lower() == "benign":
        return "Benign"
    if nom == "Heartbleed":
        return "Heartbleed"
    if nom.startswith("DoS"):
        return "DoS"
    if nom == "DDoS":
        return "DDoS"
    if nom in {"FTP-Patator", "SSH-Patator"}:
        return "Brute Force"
    if nom == "PortScan":
        return "PortScan"
    if nom == "Bot":
        return "Bot"
    if nom.startswith("Web Attack"):
        return "Web"
    if nom == "Infiltration":
        return "Infiltration"
    return nom


def echantillon_stratifie(
    X: pd.DataFrame,
    y: pd.Series,
    max_par_classe: int,
    graine: int,
) -> tuple[pd.DataFrame, pd.Series]:
    """Limite les classes nombreuses, sans retirer une classe rare."""
    generateur = np.random.default_rng(graine)
    morceaux = []
    for _, index_classe in y.groupby(y).groups.items():
        index_classe = np.asarray(list(index_classe))
        if len(index_classe) > max_par_classe:
            index_classe = generateur.choice(
                index_classe, size=max_par_classe, replace=False
            )
        morceaux.append(index_classe)
    choisis = np.concatenate(morceaux)
    generateur.shuffle(choisis)
    return X.loc[choisis], y.loc[choisis]
