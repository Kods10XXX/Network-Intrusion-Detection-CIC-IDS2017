# Synthèse des résultats

Ce document est produit par le script d'évaluation. Les nombres viennent
des tableaux de `reports/tables` et ne sont pas saisis à la main.

## Échantillon réellement utilisé

436458 flux après nettoyage, suppression des doublons et des conflits d'étiquettes. Toutes les attaques lues dans les fichiers sont conservées. Le trafic Benign est limité à 100000 flux pour tenir en mémoire. Répartition des splits : train=279332, val=69834, test=87292. Le macro-F1 du hybride compte « Anomalie non classée » comme un nom de classe inexact : le rappel et le taux de faux positifs décrivent mieux l'alerte.

| label | effectif | pourcentage | famille |
| --- | --- | --- | --- |
| DoS Hulk | 172833 | 39.6000 | DoS |
| DDoS | 128014 | 29.3300 | DDoS |
| Benign | 100000 | 22.9100 | Benign |
| DoS GoldenEye | 10282 | 2.3600 | DoS |
| FTP-Patator | 5931 | 1.3600 | Brute Force |
| DoS slowloris | 5374 | 1.2300 | DoS |
| DoS Slowhttptest | 5228 | 1.2000 | DoS |
| SSH-Patator | 3219 | 0.7400 | Brute Force |
| PortScan | 1953 | 0.4500 | PortScan |
| Web Attack Brute Force | 1470 | 0.3400 | Web |
| Bot | 1434 | 0.3300 | Bot |
| Web Attack XSS | 652 | 0.1500 | Web |
| Infiltration | 36 | 0.0100 | Infiltration |
| Web Attack Sql Injection | 21 | 0.0000 | Web |
| Heartbleed | 11 | 0.0000 | Heartbleed |

## Comparaison sur le jeu de test

Le jeu de test n'a servi ni à l'entraînement, ni au choix des seuils,
ni au réglage des hyperparamètres.

| modele | accuracy | precision_macro | recall_macro | f1_macro | precision_attaque | rappel_attaque | f1_attaque | fpr | pr_auc | temps_entrainement_s | temps_prediction_s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Random Forest | 0.9894 | 0.8120 | 0.9033 | 0.8393 | 0.9936 | 0.9972 | 0.9954 | 0.0216 | 0.9999 | 21.3600 | 1.6000 |
| Isolation Forest | — | — | — | — | 0.9735 | 0.5218 | 0.6795 | 0.0478 | 0.9572 | 1.1200 | 0.7300 |
| Autoencodeur | — | — | — | — | 0.9814 | 0.7711 | 0.8636 | 0.0492 | 0.9639 | 1.1800 | 0.7300 |
| Hybride | 0.9732 | 0.7613 | 0.8424 | 0.7846 | 0.9732 | 0.9976 | 0.9852 | 0.0923 | 0.9969 | 23.6500 | 2.3300 |

## Attaques non vues (Leave-One-Attack-Family-Out)

La famille testée est absente de l'entraînement de la forêt aléatoire.
Les détecteurs d'anomalies restent entraînés sur le trafic Benign.
Une alerte ne signifie pas que le nom de l'attaque a été reconnu, ni
qu'une véritable attaque zero-day hors de ce jeu serait détectée.

| famille | effectif_teste | rappel_random_forest | rappel_isolation_forest | rappel_autoencodeur | rappel_hybride | fpr_hybride_sur_benign_test | classe_rf_la_plus_proposee | part_de_cette_classe |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DoS | 193717 | 0.0298 | 0.7878 | 0.9202 | 0.9423 | 0.0880 | Benign | 0.9702 |
| DDoS | 128014 | 0.6336 | 0.1801 | 0.6359 | 0.6359 | 0.0902 | PortScan | 0.4661 |
| Brute Force | 9150 | 0.0042 | 0.0000 | 0.0010 | 0.0049 | 0.0892 | Benign | 0.9958 |
| Web | 2143 | 0.1876 | 0.0411 | 0.0107 | 0.2305 | 0.0858 | Benign | 0.8124 |
| PortScan | 1953 | 0.0978 | 0.0584 | 0.0563 | 0.1398 | 0.0901 | Benign | 0.9022 |
| Bot | 1434 | 0.0000 | 0.0307 | 0.0384 | 0.0384 | 0.0784 | Benign | 1.0000 |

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
- Temps d'entraînement Random Forest : 21.4 s sur 97792 flux.
- Temps d'entraînement Isolation Forest : 1.1 s sur 40000 flux normaux.
- Temps d'entraînement autoencodeur : 1.2 s sur 30000 flux normaux.
- Colonnes constantes retirées : Bwd Avg Bulk Rate, Bwd Avg Bytes/Bulk, Bwd Avg Packets/Bulk, Bwd PSH Flags, Bwd URG Flags, Fwd Avg Bulk Rate, Fwd Avg Bytes/Bulk, Fwd Avg Packets/Bulk.
