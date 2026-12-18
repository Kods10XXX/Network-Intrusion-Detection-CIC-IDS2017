"""Préparation des données.

Les règles de nettoyage reprennent le notebook
`notebooks/02-nettoyage-pretraitement.ipynb` :

- remplacer les infinis par des valeurs manquantes ;
- remplacer les longueurs d'en-tête négatives par 0 ;
- corriger les trois étiquettes Web Attack mal encodées ;
- supprimer les lignes entièrement identiques.

Deux compléments évitent une fuite ou une séparation injuste.
Ils sont appliqués après le nettoyage, sans changer ces règles :

1. Les caractéristiques identiques associées à plusieurs étiquettes
   sont retirées. Un même vecteur ne peut pas être à la fois normal
   et une attaque. Le notebook en avait compté 270 groupes (566 lignes).
2. La séparation entraînement / validation / test est faite sur des
   groupes de caractéristiques identiques, et elle est stratifiée.
   Le notebook utilisait GroupShuffleSplit, qui évite déjà la fuite,
   mais ne garantit pas que les classes rares soient des deux côtés
   et ne réserve pas de jeu de validation pour les seuils.
"""

from __future__ import annotations

import gc
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.model_selection import train_test_split

from nom_du_projet import config
from nom_du_projet.utils import assurer_dossiers, est_benign

CORRECTIONS_LABELS = {
    "Web Attack � Brute Force": "Web Attack Brute Force",
    "Web Attack � XSS": "Web Attack XSS",
    "Web Attack � Sql Injection": "Web Attack Sql Injection",
    "Web Attack – Brute Force": "Web Attack Brute Force",
    "Web Attack – XSS": "Web Attack XSS",
    "Web Attack – Sql Injection": "Web Attack Sql Injection",
    "Web Attack - Brute Force": "Web Attack Brute Force",
    "Web Attack - XSS": "Web Attack XSS",
    "Web Attack - SQL Injection": "Web Attack Sql Injection",
    "Web Attack - Sql Injection": "Web Attack Sql Injection",
}


def normaliser_labels(etiquettes: pd.Series) -> pd.Series:
    texte = etiquettes.astype(str).str.strip()
    texte = texte.replace(CORRECTIONS_LABELS)
    # Le caractère de remplacement UTF-8 peut varier selon la lecture.
    texte = texte.str.replace("\ufffd", " ", regex=False)
    texte = texte.str.replace(r"\s+", " ", regex=True).str.strip()

    def corriger(valeur: str) -> str:
        if not valeur.lower().startswith("web attack"):
            return valeur
        reste = valeur[10:].strip(" -–—:")
        reste_bas = reste.lower()
        if "brute" in reste_bas:
            return "Web Attack Brute Force"
        if "xss" in reste_bas:
            return "Web Attack XSS"
        if "sql" in reste_bas:
            return "Web Attack Sql Injection"
        return valeur

    return texte.map(corriger)


def nettoyer_dataframe(df: pd.DataFrame, exiger_label: bool = True) -> pd.DataFrame:
    """Applique les mêmes règles que le notebook de prétraitement."""
    df = df.copy()
    df.columns = [str(colonne).strip() for colonne in df.columns]
    if "Label" not in df.columns:
        if exiger_label:
            raise ValueError("La colonne Label est absente.")
    else:
        df["Label"] = normaliser_labels(df["Label"])

    colonnes_numeriques = df.select_dtypes(include="number").columns
    df[colonnes_numeriques] = df[colonnes_numeriques].replace(
        [np.inf, -np.inf], np.nan
    )

    for colonne in config.COLONNES_LONGUEURS_NEGATIVES:
        if colonne not in df.columns:
            continue
        df[colonne] = df[colonne].mask(df[colonne] < 0, np.nan)
        df[colonne] = df[colonne].fillna(0)

    # Les autres NaN éventuels viennent des infinis. Ils étaient absents
    # dans l'exploration déjà réalisée. On les remplace par 0 seulement
    # s'il en reste, pour qu'un modèle puisse être ajusté.
    reste = int(df[colonnes_numeriques].isna().sum().sum())
    if reste:
        df[colonnes_numeriques] = df[colonnes_numeriques].fillna(0)

    for colonne in colonnes_numeriques:
        df[colonne] = df[colonne].astype("float32")
    return df


def lister_fichiers_bruts() -> list[Path]:
    dossier = config.DONNEES_BRUTES
    trouves = []
    for nom in config.FICHIERS_PARQUET:
        chemin = dossier / nom
        if not chemin.exists():
            candidats = list(dossier.rglob(nom))
            if not candidats:
                raise FileNotFoundError(
                    f"Fichier introuvable : {chemin}. "
                    "Placez les huit Parquet CIC-IDS2017 dans data/raw/cicids2017."
                )
            chemin = candidats[0]
        trouves.append(chemin)
    return trouves


def decompresser_si_besoin() -> None:
    """Dézippe l'archive Kaggle si les Parquet ne sont pas encore extraits."""
    archive = config.DONNEES_BRUTES.parent / "cicids2017.zip"
    deja_la = (config.DONNEES_BRUTES / config.FICHIERS_PARQUET[0]).exists()
    if deja_la or not archive.exists():
        return
    assurer_dossiers(config.DONNEES_BRUTES)
    with zipfile.ZipFile(archive) as fichier_zip:
        fichier_zip.extractall(config.DONNEES_BRUTES)


def _echantillonner_lot(df: pd.DataFrame, indice_lot: int) -> pd.DataFrame:
    """Garde toutes les attaques du lot et une fraction du trafic normal."""
    normal = est_benign(df["Label"])
    attaques = df.loc[~normal]
    benin = df.loc[normal]
    if len(benin):
        taille = max(1, int(round(len(benin) * config.FRACTION_BENIGN_PAR_LOT)))
        taille = min(taille, len(benin))
        benin = benin.sample(n=taille, random_state=config.GRAINE + indice_lot)
    return pd.concat([attaques, benin], ignore_index=True)


def construire_echantillon(force: bool = False) -> pd.DataFrame:
    """Construit et enregistre l'échantillon utilisé pour la modélisation."""
    if config.FICHIER_ECHANTILLON.exists() and not force:
        return pd.read_parquet(config.FICHIER_ECHANTILLON)

    decompresser_si_besoin()
    assurer_dossiers(config.DONNEES_PREPAREES)
    morceaux = []
    indice_lot = 0

    for fichier in lister_fichiers_bruts():
        print(f"Lecture de {fichier.name}")
        parquet = pq.ParquetFile(fichier)
        for lot in parquet.iter_batches(batch_size=100_000):
            df_lot = nettoyer_dataframe(lot.to_pandas())
            morceaux.append(_echantillonner_lot(df_lot, indice_lot))
            indice_lot += 1
            del df_lot
        gc.collect()

    df = pd.concat(morceaux, ignore_index=True)
    del morceaux
    gc.collect()

    avant_doublons = len(df)
    colonnes_sans_label = [c for c in df.columns if c != "Label"]
    df = df.drop_duplicates(keep="first").reset_index(drop=True)

    # Conflits : mêmes caractéristiques, étiquettes différentes.
    df["groupe"] = pd.util.hash_pandas_object(
        df[colonnes_sans_label], index=False
    ).astype("int64")
    nb_labels = df.groupby("groupe")["Label"].transform("nunique")
    conflits = int((nb_labels > 1).sum())
    df = df.loc[nb_labels == 1].reset_index(drop=True)

    normal = est_benign(df["Label"])
    benin = df.loc[normal]
    attaques = df.loc[~normal]
    if len(benin) > config.CIBLE_BENIGN:
        benin = benin.sample(n=config.CIBLE_BENIGN, random_state=config.GRAINE)
    df = pd.concat([benin, attaques], ignore_index=True)
    df = ajouter_separation(df)

    print(
        f"Échantillon : {len(df)} flux "
        f"(lots réduits depuis {avant_doublons} lignes, "
        f"conflits retirés : {conflits})."
    )
    print(df["split"].value_counts().to_string())
    df.to_parquet(config.FICHIER_ECHANTILLON, index=False)
    return df


def _separer_groupes(
    meta: pd.DataFrame, taille_test: float, graine: int
) -> tuple[set[int], set[int]]:
    """Sépare des groupes, pas des lignes, en respectant les classes."""
    comptes = meta["Label"].value_counts()
    assez = meta[meta["Label"].isin(comptes[comptes >= 2].index)]
    trop_rares = meta[meta["Label"].isin(comptes[comptes < 2].index)]

    identifiants_train, identifiants_test = train_test_split(
        assez["groupe"].to_numpy(),
        test_size=taille_test,
        random_state=graine,
        stratify=assez["Label"].to_numpy(),
    )
    cote_train = set(int(v) for v in identifiants_train)
    cote_train.update(int(v) for v in trop_rares["groupe"].tolist())
    cote_test = set(int(v) for v in identifiants_test)
    return cote_train, cote_test


def ajouter_separation(df: pd.DataFrame) -> pd.DataFrame:
    """Ajoute la colonne split : train, val ou test."""
    meta = df.groupby("groupe", sort=False)["Label"].first().reset_index()
    groupes_reste, groupes_test = _separer_groupes(
        meta, config.TAILLE_TEST, config.GRAINE
    )
    meta_reste = meta[meta["groupe"].isin(groupes_reste)]
    groupes_train, groupes_val = _separer_groupes(
        meta_reste, config.TAILLE_VALIDATION_DANS_RESTE, config.GRAINE + 1
    )

    df = df.copy()
    df["split"] = "train"
    df.loc[df["groupe"].isin(groupes_val), "split"] = "val"
    df.loc[df["groupe"].isin(groupes_test), "split"] = "test"

    melange = int(df.groupby("groupe")["split"].nunique().max())
    if melange != 1:
        raise RuntimeError("Un groupe de caractéristiques est dans deux splits.")
    return df


def colonnes_explicatives(df: pd.DataFrame) -> list[str]:
    reservees = {"Label", "groupe", "split"}
    return [c for c in df.columns if c not in reservees]


def retirer_colonnes_constantes(
    train: pd.DataFrame, autres: list[pd.DataFrame], colonnes: list[str]
) -> list[str]:
    """Les colonnes sans variation dans l'entraînement ne sont pas utilisées."""
    conservees = []
    for colonne in colonnes:
        if train[colonne].nunique(dropna=False) > 1:
            conservees.append(colonne)
    return conservees


def decouper(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    return {
        nom: df.loc[df["split"] == nom].copy()
        for nom in ("train", "val", "test")
    }
