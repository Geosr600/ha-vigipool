# Matériels et commandes

État de la version 0.8.0. L'intégration gère 13 types de modules CCEI en MQTT local ; 9 acceptent des commandes, 4 sont en lecture seule.

| Module | Préfixe MQTT | Rôle | Commandes | Vérification |
| --- | --- | --- | --- | --- |
| [Phileo VP](#phileo-vp) | `phileox` | Régulation pH | Oui | Matériel réel |
| [Zelia VP](#zelia-vp) | `zelix` | Électrolyseur | Oui | Matériel réel |
| [Antea OX](#antea-ox) | `anteaox` | Sonde redox | Oui | Matériel réel |
| [Oxeo VP](#oxeo-vp) | `oxeox` | Chlore liquide | Oui | Relevés kalhimeo, capture réelle |
| [Tild VP](#tild-vp) | `tild` | Coffret filtration / éclairage | Oui | Relevés kalhimeo, capture réelle |
| [Antea VS](#antea-vs) | `anteavs` | Pompe à vitesse variable | Oui | Relevés kalhimeo, capture réelle |
| [Antea M](#antea-m) | `anteam` | Coffret multifonction | Oui | Modèles CCEI |
| [Daisy pH / Daisy OX](#daisy-ph-et-daisy-ox) | `daisyph` / `daisyox` | Dosage pH / chlore | Oui | Modèles CCEI |
| [VigiBrio](#vigibrio) | `x312` | Projecteur | Oui | Modèles CCEI |
| [Ofix VP](#ofix-vp-et-lynx-vp-lecture-seule) | `ziphox` | Sonde pH / redox / température | Non | Modèles CCEI |
| [Lynx VP](#ofix-vp-et-lynx-vp-lecture-seule) | `lynx` | Pompe doseuse | Non | Modèles CCEI |
| [VigiW@tt](#vigiwtt-lecture-seule) | `vigiwatt` | Compteur électrique | Non | Modèles CCEI |
| [Autre module](#module-sans-table) (Tild RC…) | `<type>` | — | Non | Capteurs génériques et bruts |

« Relevés kalhimeo » : tables établies d'après [kalhimeo/ha-tild-vp](https://github.com/kalhimeo/ha-tild-vp), sans test direct. « Capture réelle » : topics et valeurs vérifiés sur une capture MQTT d'un module installé (décembre 2026), sans test des commandes.

Tous les modules exposent aussi le signal, et selon le cas le firmware, la version matérielle et le numéro de série. Les entités marquées « désactivée » s'activent dans la fiche de l'appareil.

## Traitement de l'eau

Les modules de dosage (Phileo VP, Oxeo VP, Daisy pH, Daisy OX) suivent leur bidon avec quatre entités :

- **Bidon restant** (capteur) : les litres restants, décomptés par le module lui-même (`vol_bac`).
- **Volume du bidon** (nombre, 0,5 à 60 L) : la taille de votre bidon. Elle est gardée dans Home Assistant, pas envoyée au module.
- **Bidon remplacé** (bouton) : remet « Bidon restant » à la valeur de « Volume du bidon ».
- **Bidon restant (réglage)** (nombre, 0 à 60 L) : écrit directement les litres restants dans le module, pour un bidon entamé.

Les capteurs « Défaut », « Dose max journalière atteinte » et « Mesure redox invalide » sont classés en diagnostic, comme « Registre d'erreur ».

### Phileo VP

| Commande | Type | Valeurs |
| --- | --- | --- |
| Consigne pH | Nombre | 6,8 à 7,6 (pas 0,05) |
| Dose max par jour | Nombre | 0 à 3 L (pas 0,1) |
| Mode spa | Interrupteur | marche / arrêt |
| Mode hivernage | Interrupteur | marche / arrêt |
| Cible de calibration pH | Nombre | 4 à 10 — désactivée |

Lecture : pH, mode pH (pH- / pH+), pompe doseuse, débit, injecté aujourd'hui et total, dose max atteinte, défaut, registre d'erreur, dates de mise en service, liaison cloud.

### Oxeo VP

| Commande | Type | Valeurs |
| --- | --- | --- |
| Consigne redox | Nombre | 500 à 750 mV (pas 10) |
| Dose max par jour | Nombre | 0 à 5 L (pas 0,1) |
| Priorité pH | Interrupteur | marche / arrêt : le chlore n'est injecté que si le pH est correct |
| Mode hivernage | Interrupteur | marche / arrêt |
| Mode spa | Interrupteur | marche / arrêt |
| Cible de calibration redox | Nombre | 550 à 750 mV — désactivée |

Lecture : redox, mesure redox invalide (hors 100–900 mV, l'Oxeo n'injecte plus), pompe doseuse, injecté aujourd'hui et total, dose max atteinte, défaut, registre d'erreur, liaison cloud, mise en service ; mise en service de la sonde, mode redox (code), correction redox (mV) et source redox (désactivés).

L'Oxeo VP ne mesure et n'injecte qu'avec du débit, détecté par le Phileo VP : 2 minutes après la mise sous tension, puis 2 minutes après le retour du débit. Chaque module a son interrupteur d'hivernage et de spa ; les autres suivent d'eux-mêmes.

### Zelia VP

| Commande | Type | Valeurs |
| --- | --- | --- |
| Mode électrolyse | Sélecteur | Arrêt, Programmé, Auto, Régulé |
| Mode choc | Interrupteur | marche / arrêt |
| Durée du choc | Nombre | 1 à 24 h |
| Puissance | Nombre | 0 à 100 % |
| Durée de production théorique | Nombre | 1 à 24 h |
| Température mini de production | Nombre | 10 à 25 °C (pas 0,5) |
| Consigne redox (mode Régulé) | Nombre | 500 à 800 mV (pas 10) |
| Dureté de l'eau | Sélecteur | Très douce … Très dure (6 niveaux) |
| Mode hivernage | Interrupteur | marche / arrêt |

Choisir un mode d'électrolyse arrête aussi un choc en cours, comme dans l'appli.

Lecture : température de l'eau, production de chlore (g/h), état de production, débit, couverture (ouverte / fermée), conductivité, tension et courant de cellule, durées de production, température interne, défaut, code erreur, liaison cloud.

### Antea OX

| Commande | Type | Valeurs |
| --- | --- | --- |
| Mode hivernage | Interrupteur | marche / arrêt |
| Cible de calibration redox | Nombre | 200 à 900 mV — désactivée |
| Correction redox | Nombre | −200 à +200 mV — désactivée |

Lecture : redox, débit, défaut, registre d'erreur, mise en service de la sonde, liaison cloud.

### Daisy pH et Daisy OX

| Commande | Type | Daisy pH | Daisy OX |
| --- | --- | --- | --- |
| Consigne | Nombre | pH 6,8 à 7,6 (pas 0,1) | 500 à 700 mV (pas 50) |
| Dose max par jour | Nombre | 0 à 2 L | 0 à 2 L |

Lecture : Daisy pH — pompe doseuse, injecté aujourd'hui et total, mode pH (code) ; Daisy OX — redox.

### Ofix VP et Lynx VP (lecture seule)

- Ofix VP : pH, redox, température de l'eau, débit.
- Lynx VP : injection en cours, injecté aujourd'hui et total.

## Coffrets et pompe

### Tild VP

| Commande | Type | Valeurs |
| --- | --- | --- |
| Marche continue filtration | Interrupteur | marche continue / programme |
| Minuterie d'éclairage | Nombre | 0 à 1440 min (pas 15) : allume l'éclairage et l'éteint au bout du temps choisi, 0 annule |
| Marche continue auxiliaire | Interrupteur | marche continue / programme |
| Auxiliaire asservi à la filtration | Interrupteur | marche / arrêt |
| Forcer la filtration par l'auxiliaire | Interrupteur | marche / arrêt |
| Auxiliaire régulé par le Tild, condition température mini, condition consigne redox | Interrupteurs | marche / arrêt — désactivés |
| Consigne de température | Nombre | 10 à 40 °C |
| Protection hors-gel | Sélecteur | Désactivé, 0 °C, 1 °C, 2 °C |
| Éclairage | Lumière | marche / arrêt, effets (couleurs et séquences), luminosité en 4 niveaux |
| Couleur / séquence | Sélecteur | 12 couleurs, 7 séquences |
| Intensité de l'éclairage | Sélecteur | 25, 50, 75, 100 % |
| Vitesse des séquences | Sélecteur | Lente, Normale, Rapide |
| Forcer la filtration pendant l'éclairage | Interrupteur | marche / arrêt (comme dans l'appli : allumer l'éclairage lance aussi la pompe) |
| Correction de la sonde | Nombre | −3 à +3 °C — désactivée |
| Mode hivernage | Interrupteur | marche / arrêt |
| Consigne redox | Nombre | 500 à 800 mV — désactivée (auxiliaire « Régulation Orp ») |

L'éclairage et la minuterie ne s'allument que **couverture ouverte**, comme dans l'appli CCEI : couverture fermée, le Tild éteint aussitôt. L'intégration refuse alors la commande avec le message « Ouvrez la couverture ». Éteindre reste possible.

L'interrupteur « Filtration » affiche l'état réel de la pompe (`flow_on`) et commande le forçage (`filt_state`). L'interrupteur auxiliaire ne change que le bit 0 de `aux_conf` ; les autres réglages sont conservés.

Lecture : température de l'eau, filtration en marche, débit, statut filtration (causes de marche), auxiliaire en marche, statut, type et configuration de l'auxiliaire, température mini de l'auxiliaire, couverture (ouverte / fermée), fin de la minuterie d'éclairage (heure ou « Aucune »), coucher du soleil, registre d'erreur, liaison cloud, mise en service. Codes bruts désactivés : type d'éclairage, coupure éclairage, contre-lavage, intervalle d'entretien, précision température, sources température et redox.

Programmes hebdomadaires (filtration, auxiliaire, éclairage) : affichés décodés dans les capteurs « Programme … » (créneaux, jours, vitesse dans les attributs). Le programme d'éclairage a un autre format (couleur, intensité, heure de début et durée) : il est décodé en lecture seule.

Les programmes de filtration et d'auxiliaire se modifient avec l'action `vigipool_local.set_schedule`, appliquée au capteur du programme. Seul le programme indiqué change, et les champs absents gardent leur valeur :

```yaml
action: vigipool_local.set_schedule
target:
  entity_id: sensor.tild_vp_programme_filtration
data:
  program: 1            # 1 ou 2
  enabled: true
  days: [mon, tue, wed, thu, fri, sat, sun]
  slots:                # 3 au maximum, par quarts d'heure, de 00:00 à 24:00
    - start: "08:00"
      end: "12:00"
    - start: "14:00"
      end: "18:00"
  speed: eco            # auto, eco, normal, boost — filtration seulement
  thermoregulated: true # filtration seulement
```

L'action refuse d'écrire quand la trame actuelle n'est pas entièrement comprise ou qu'une valeur est invalide.

### Antea M

| Commande | Type | Valeurs |
| --- | --- | --- |
| Mode filtration | Sélecteur | OFF, ON, PROG, AUTO |
| Mode éclairage | Sélecteur | OFF, ON, PROG, AUTO |
| Mode auxiliaire 1 | Sélecteur | OFF, ON, PROG, AUTO |
| Mode auxiliaire 2 | Sélecteur | OFF, ON, PROG, AUTO |
| Couleur / séquence | Sélecteur | 12 couleurs, 7 séquences |
| Intensité de l'éclairage | Sélecteur | 25, 50, 75, 100 % |
| Vitesse des séquences | Sélecteur | Lente, Normale, Rapide |
| Consigne redox | Nombre | 300 à 990 mV (pas 10) |

Lecture : température, redox, états réels de la filtration, de l'éclairage et des auxiliaires 1 et 2, type de l'auxiliaire 1.

### Antea VS

| Commande | Type | Valeurs |
| --- | --- | --- |
| Vitesse de la pompe | Sélecteur | Automatique, Éco, Normal, Boost |
| Mode skimmer | Interrupteur | marche / arrêt |

Le sélecteur lit et commande `filt_speed` (un Antea VS réel ne publie pas le `filt_mode` des modèles CCEI). Une vitesse choisie est forcée (129 = Éco, 130 = Normal, 131 = Boost) ; « Automatique » écrit une valeur non forcée et l'Antea VS choisit alors lui-même la vitesse (température, volet, PAC…). Le skimmer s'active en écrivant 1 (relu 129) et s'arrête en écrivant 128 (relu 0). Lecture confirmée sur un module réel ; valeurs de commande d'après kalhimeo, à confirmer.

Lecture : vitesse de filtration réelle (Arrêt, Éco, Normal, Boost, Vitesse 4 ; attribut `forcee`), registre d'erreur, identifiant et configuration de la pompe, liaison cloud, mise en service.

## Autres modules

### VigiBrio

| Commande | Type | Valeurs |
| --- | --- | --- |
| Projecteur | Lumière | marche / arrêt, luminosité, couleur, effets (8 séquences) |
| Vitesse des effets | Nombre | 50, 100 ou 150 % |
| Minuterie | Nombre | 0 à 1485 min (pas 15) |

Séquences : Arc-en-ciel, Fun, Océan, Flamme, Parade, Élégant, Horizon, Psyche. Couleur et séquence s'écrivent dans `x3_color` : `#rrggbb` pour une couleur fixe, une trame `S…` pour une séquence (celles des modèles et du plugin Jeedom de CCEI). Non vérifié sur un projecteur réel.

Lecture : ambiance en cours (nom de la séquence, ou couleur `#rrggbb`).

### VigiW@tt (lecture seule)

Puissance, courant, tension, fréquence, facteur de puissance, numéro et firmware du compteur.

### Module sans table

Tild RC ou nouveau produit CCEI : aucune commande. Les champs connus (température, pH, redox, débit, injection, signal…) deviennent des capteurs typés ; tout le reste apparaît en capteurs bruts. Les diagnostics de l'intégration listent tous les topics reçus, pour cartographier le module.
