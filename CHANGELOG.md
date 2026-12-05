# Changelog

## 0.6.1
- Tild VP : nouveau capteur « Couverture fermée » (`couv_on`), pour les coffrets reliés au contact du volet roulant.

## 0.6.0
- Tild VP : l'interrupteur « Filtration » suit désormais l'état réel de la pompe (`flow_on`), y compris pendant un brassage programmé ou hors-gel ; la commande reste envoyée sur `filt_state`. Nouveau capteur de diagnostic « Forçage filtration (code) ».
- Tild VP : l'interrupteur « Auxiliaire » ne modifie plus que le bit marche/arrêt de `aux_conf` — les autres réglages (asservissement à la filtration, priorité, consignes) étaient écrasés auparavant. Nouveaux capteurs « État auxiliaire » et « Type d'auxiliaire ».
- Tild VP et Antea M : choix de la couleur ou de la séquence d'éclairage, de l'intensité et de la vitesse des séquences.
- Antea M : états réels de la filtration, de l'éclairage et des auxiliaires 1 et 2 ; type de l'auxiliaire 1.
- Les entités d'auxiliaire prennent le type configuré dans leur nom, par ex. « Mode auxiliaire 1 (Traitement) ».
- Choix des entités à créer pendant l'installation, puis via **Configurer** sur l'intégration.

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
