# Changelog

## 0.5.0
- Phileo VP : cible de calibration pH, correction pH (lecture seule, valeur brute), date de mise en service de la sonde.
- Zelia VP : type de cellule, correction et précision de la température, intervalle de rafraîchissement, source redox (lecture seule, valeurs brutes).
- Antea OX : priorité (lecture seule).
- Phileo VP, Zelia VP, Antea OX : liaison au cloud Vigipool, version matérielle ; date de mise en service et numéro de série sur Phileo VP et Zelia VP.
- Le firmware et la version matérielle apparaissent dans la fiche de l'appareil.
- Les réglages de calibration et les valeurs brutes sont désactivés par défaut.

## 0.4.2
- La « Consigne redox » du Zelia VP (mode Régulé) est désormais activée par défaut.

## 0.4.1
- Nouveau : réglage « Dureté de l'eau » du Zelia VP (de très douce à très dure), dans la configuration de l'appareil.

## 0.4.0
- Capteur « Bidon restant » sur les modules de dosage (Phileo VP, Oxeo VP, Daisy pH) : contenance moins le volume injecté depuis le dernier remplacement, pourcentage et jours restants estimés. Conservé aux redémarrages.
- Bouton « Bidon remplacé ».
- Clé stable sur chaque entité, pour la détection automatique par la carte Vigipool.

## 0.3.0
- Première version publiée : recherche automatique de la centrale, découverte des modules, Phileo VP, Zelia VP et Antea OX vérifiés sur matériel réel, tables des autres modules CCEI, catalogue générique, logo.
