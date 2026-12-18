# Compréhension métier

## Question

Peut-on, à partir des flux CIC-IDS2017, distinguer le trafic normal
des attaques connues, et signaler une famille d'attaques retirée de
l'entraînement supervisé ?

## Décision visée

Pour un flux déjà transformé en caractéristiques CICFlowMeter, le
prototype répond trois choses :

- une classe proposée par la forêt aléatoire ;
- un score d'anomalie ;
- une décision hybride : classe connue, anomalie non classée, ou Benign.

## Critère de succès pour le cours

Le projet est réussi s'il compare les modèles avec des métriques
adaptées au déséquilibre (macro-F1, rappel, taux de faux positifs,
PR-AUC), s'il documente une expérience de famille non vue sans fuite
de données, et si les limites sont énoncées. Il n'y a pas de seuil
de détection imposé par un exploitant réseau.

## Contraintes

- Jeu : CIC-IDS2017, version Parquet sans métadonnées, 15 classes.
- Méthode : CRISP-DM.
- Modèles retenus avant ce dépôt de code : Random Forest, Isolation
  Forest entraînée sur Benign, autoencodeur sur le trafic normal.
- Pas de stacking ajouté : une règle explicite suffit à combiner les
  sorties, et elle s'explique à l'oral.
- Les explications (SHAP, erreur de reconstruction) ne sont pas
  présentées comme des causes.

## Ce que le système ne promet pas

Il ne surveille pas un réseau en temps réel, il ne lit pas de PCAP,
et une alerte sur une famille absente de l'entraînement reste une
expérience interne au jeu de données.
