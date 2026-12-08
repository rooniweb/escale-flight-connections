# ADR 0002 — Table de MCT injectable, valeurs de démonstration explicites

- Statut : accepté
- Date : 2026-12-08

## Contexte

Le MCT réel dépend de l'aéroport, des terminaux, du type de correspondance et d'accords entre transporteurs. Les jeux de MCT officiels ne sont pas en accès libre. Inventer des valeurs « officielles » serait trompeur ; ne pas en avoir empêche de calculer la cible du modèle.

## Décision

- Le MCT est calculé par `min_connect_minutes(inbound, outbound, table, airports)` à partir d'une `MctTable` **injectable** : règle par aéroport (intérieure, internationale, supplément de changement de terminal) et règle par défaut.
- La table livrée, `DEMO_MCT_TABLE`, contient des **hypothèses de démonstration** plausibles, documentées comme telles dans le code et la documentation. Ce ne sont pas des MCT publiés.
- Le type de correspondance est « intérieur » si les trois aéroports (origine, correspondance, destination du sortant) sont dans le même pays, « international » sinon. Un aéroport absent du référentiel provoque une erreur explicite plutôt qu'une supposition.

## Conséquences

- Remplacer la table par une source de référence ne change pas le code appelant.
- Les distinctions fines (transfrontalier Canada–États-Unis, prédédouanement, accords intercompagnies) ne sont pas modélisées ; elles pourront l'être par de nouvelles catégories de règle.
- Toute évaluation du modèle calculée avec la table de démonstration doit le mentionner.
