"""Réglages du projet.

Les choix numériques sont fixés avant l'évaluation sur le jeu de test.
Ils ne sont pas ajustés pour améliorer le score affiché.
"""

from pathlib import Path

# Racine du dépôt, quel que soit le dossier depuis lequel on lance un script.
RACINE = Path(__file__).resolve().parents[1]

DONNEES_BRUTES = RACINE / "data" / "raw" / "cicids2017"
DONNEES_PREPAREES = RACINE / "data" / "processed"
FICHIER_ECHANTILLON = DONNEES_PREPAREES / "echantillon_modelisation.parquet"
FICHIER_EXEMPLE = DONNEES_PREPAREES / "exemple_flux.csv"

DOSSIER_MODELES = RACINE / "models"
FICHIER_MODELE = DOSSIER_MODELES / "systeme_hybride.joblib"
FICHIER_MODELE_AMELIORE = DOSSIER_MODELES / "systeme_ameliore.joblib"

DOSSIER_RAPPORTS = RACINE / "reports"
DOSSIER_FIGURES = DOSSIER_RAPPORTS / "figures"
DOSSIER_TABLEAUX = DOSSIER_RAPPORTS / "tables"

GRAINE = 42

# Part du trafic Benign conservée.
# Le jeu complet compte environ 2,2 millions de flux. Cette machine dispose
# d'environ 8 Go de mémoire, dont une petite part est libre pendant le
# travail. On garde donc toutes les attaques et un échantillon aléatoire
# de flux normaux. Le taux de faux positifs reste calculé seulement sur
# des flux Benign. L'accuracy, elle, dépend de cette proportion et doit
# être lue avec la répartition réelle de l'échantillon.
CIBLE_BENIGN = 100_000
FRACTION_BENIGN_PAR_LOT = 0.06

# Séparation par groupes de caractéristiques identiques.
TAILLE_TEST = 0.20
TAILLE_VALIDATION_DANS_RESTE = 0.20

# Plafonds d'entraînement. Ils limitent le temps et la mémoire.
# Le jeu de test, lui, n'est pas réduit une seconde fois.
RF_MAX_PAR_CLASSE = 25_000
RF_ARBRES = 60
RF_PROFONDEUR = 16
IF_MAX_BENIGN = 40_000
IF_ARBRES = 100
AE_MAX_BENIGN = 30_000
AE_COUCHES = (32, 8, 32)
AE_ITERATIONS = 15

# Chaque détecteur d'anomalie accepte environ 5 % de faux positifs
# sur le trafic normal de validation. Le test ne sert pas à choisir ce seuil.
FPR_CIBLE_VALIDATION = 0.05

# Une famille est écartée de l'expérience « attaque non vue » si elle
# contient trop peu de flux pour une estimation stable.
EFFECTIF_MIN_FAMILLE = 500

# Colonnes dont une valeur négative est aberrante dans ce jeu
# (longueurs d'en-tête). Les valeurs -1 des fenêtres TCP sont conservées :
# elles sont très fréquentes et servent de marqueur « fenêtre absente »,
# pas d'une longueur physique.
COLONNES_LONGUEURS_NEGATIVES = [
    "Fwd Header Length",
    "Bwd Header Length",
    "Fwd Seg Size Min",
]

FICHIERS_PARQUET = [
    "Benign-Monday-no-metadata.parquet",
    "Botnet-Friday-no-metadata.parquet",
    "Bruteforce-Tuesday-no-metadata.parquet",
    "DDoS-Friday-no-metadata.parquet",
    "DoS-Wednesday-no-metadata.parquet",
    "Infiltration-Thursday-no-metadata.parquet",
    "Portscan-Friday-no-metadata.parquet",
    "WebAttacks-Thursday-no-metadata.parquet",
]
