# Matériels et commandes

État de la version 0.7.1. Chaque tableau liste les entités créées par l'intégration, avec le topic MQTT correspondant.

Les topics sont donnés sous la forme `<type de donnée>/<nom>/<qualificatif>` ; le topic complet est `<préfixe>_<MAC>/…/reported` en lecture et `…/desired` en écriture. La colonne « Activée » indique si l'entité est créée activée ; les autres s'activent dans la fiche de l'appareil.

| Module | Préfixe MQTT | Rôle | Commandes | Lectures | Vérification |
| --- | --- | --- | --- | --- | --- |
| [Phileo VP](#phileo-vp) | `phileox` | Régulation pH | 6 | 17 | Matériel réel |
| [Oxeo VP](#oxeo-vp) | `oxeox` | Chlore liquide | 5 | 12 | Relevés kalhimeo |
| [Zelia VP](#zelia-vp) | `zelix` | Électrolyseur au sel | 9 | 25 | Matériel réel |
| [Antea OX](#antea-ox) | `anteaox` | Sonde redox | 3 | 12 | Matériel réel |
| [Daisy pH](#daisy-ph) | `daisyph` | Dosage pH | 3 | 7 | Modèles CCEI |
| [Daisy OX](#daisy-ox) | `daisyox` | Dosage chlore | 3 | 4 | Modèles CCEI |
| [Ofix VP](#ofix-vp) | `ziphox` | Sonde pH / redox / température | 0 | 6 | Modèles CCEI |
| [Lynx VP](#lynx-vp) | `lynx` | Pompe doseuse | 0 | 6 | Modèles CCEI |
| [Tild VP](#tild-vp) | `tild` | Coffret filtration / éclairage | 10 | 18 | Relevés kalhimeo |
| [Antea M](#antea-m) | `anteam` | Coffret multifonction | 8 | 9 | Modèles CCEI |
| [Antea VS](#antea-vs) | `anteavs` | Pompe à vitesse variable | 1 | 8 | Relevés kalhimeo |
| [VigiBrio](#vigibrio) | `x312` | Projecteur | 3 | 4 | Modèles CCEI |
| [VigiW@tt](#vigiwtt) | `vigiwatt` | Compteur électrique | 0 | 9 | Modèles CCEI |
| [Autre module](#autre-module) (Tild RC…) | `<type>` | — | 0 | selon topics | Capteurs génériques et bruts |

« Relevés kalhimeo » : tables établies d'après [kalhimeo/ha-tild-vp](https://github.com/kalhimeo/ha-tild-vp), sans test direct. « Modèles CCEI » : tables tirées des modèles publiés par CCEI, non vérifiées sur matériel.

Les valeurs brutes 65534 et 65535 signifient « invalide / non configuré » : elles sont ignorées sur les mesures et les consignes.

## Phileo VP

Régulation pH — préfixe `phileox`.

### Commandes

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Consigne pH | Nombre | 6,8 à 7,6, pas 0,05 (brut ÷ 100) | `u16_w/consigne_ph/consigne` | Oui |
| Volume du bidon | Nombre | 1 à 60 L, pas 1 (brut ÷ 100) | `u16_w/vol_bac/info` | Oui |
| Dose max par jour | Nombre | 0 à 3 L, pas 0,1 (brut ÷ 100) | `u16_w/vol_max_24h/info` | Oui |
| Mode spa | Interrupteur | 1 = marche, 0 = arrêt | `u8_w/spa_mode/info` | Oui |
| Mode hivernage | Interrupteur | 1 = marche, 0 = arrêt | `u8_w/winter_mode/info` | Oui |
| Cible de calibration pH | Nombre | 4 à 10, pas 0,01 (brut ÷ 100) | `u16_w/ph_calibration_target/info` | Non |

### Lectures

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| pH | Capteur | valeur brute (brut ÷ 100) | `u16_r/value_ph/value` | Oui |
| Pompe doseuse | Capteur binaire | 1 = actif, 0 = inactif | `u8_r/inject_on/value` | Oui |
| Débit | Capteur binaire | 1 = actif, 0 = inactif | `u8_r/flow_on/value` | Oui |
| Injecté aujourd'hui | Capteur | L (brut ÷ 100) | `u16_r/vol_24h_inject/info` | Oui |
| Injecté total | Capteur | L (brut ÷ 100) | `u16_r/vol_tot_inject/value` | Oui |
| Dose max journalière atteinte | Capteur binaire | actif si le bit 31 est à 1 | `u32_r/error/info` | Oui |
| Défaut | Capteur binaire | actif si valeur > 0 | `u32_r/error/info` | Oui |
| Registre d'erreur | Diagnostic | `OK` ou liste des bits actifs (bit 31 = dose max journalière atteinte) | `u32_r/error/info` | Oui |
| Mode pH | Diagnostic | 0 = pH-, 1 = pH+ | `u8_r/mode_ph/info` | Oui |
| Signal Wi-Fi | Diagnostic | dBm | `i8_r/rssi/info` | Oui |
| Firmware | Diagnostic | version, ex. 5.30 | `u16_r/sw_vers/info` | Oui |
| Correction pH (brut) | Diagnostic | valeur brute | `i8_w/ph_adjust/info` | Non |
| Mise en service de la sonde | Diagnostic | date et heure | `u32_w/date_mes_ph/info` | Oui |
| Mise en service | Diagnostic | date et heure | `u32_w/date_mes/info` | Oui |
| Cloud Vigipool | Capteur binaire | 1 = actif, 0 = inactif | `u8_r/server_on/info` | Oui |
| Version matérielle | Diagnostic | texte | `u8_r/hw_vers/info` | Oui |
| Numéro de série | Diagnostic | texte | `s33_r/serial_num/info` | Non |

- Le capteur « Bidon restant » (L, avec pourcentage et jours restants en attributs) et le bouton « Bidon remplacé » sont calculés par l'intégration à partir du volume du bidon et du total injecté.
- La consigne pH est lue sur le qualificatif `info` (puis `consigne`) et écrite sur `consigne`.

## Oxeo VP

Chlore liquide — préfixe `oxeox`.

### Commandes

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Consigne redox | Nombre | 500 à 750 mV, pas 10 | `u16_w/consigne_orp/consigne` | Oui |
| Volume du bidon | Nombre | 1 à 60 L, pas 1 (brut ÷ 100) | `u16_w/vol_bac/info` | Oui |
| Dose max par jour | Nombre | 0 à 3 L, pas 0,1 (brut ÷ 100) | `u16_w/vol_max_24h/info` | Oui |
| Priorité pH | Interrupteur | 1 = marche, 0 = arrêt | `u8_w/priority/info` | Non |
| Mode hivernage | Interrupteur | 1 = marche, 0 = arrêt | `u8_w/winter_mode/info` | Non |

### Lectures

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Redox (ORP) | Capteur | mV | `u16_r/value_orp/value` | Oui |
| Pompe doseuse | Capteur binaire | 1 = actif, 0 = inactif | `u8_r/inject_on/value` | Oui |
| Injecté aujourd'hui | Capteur | L (brut ÷ 100) | `u16_r/vol_24h_inject/info` | Oui |
| Injecté total | Capteur | L (brut ÷ 100) | `u16_r/vol_tot_inject/value` | Oui |
| Dose max journalière atteinte | Capteur binaire | actif si le bit 31 est à 1 | `u32_r/error/info` | Oui |
| Défaut | Capteur binaire | actif si valeur > 0 | `u32_r/error/info` | Oui |
| Registre d'erreur | Diagnostic | `OK` ou liste des bits actifs (bit 31 = dose max journalière atteinte) | `u32_r/error/info` | Oui |
| Signal | Diagnostic | dBm | `i8_r/rssi/info` | Oui |
| Firmware | Diagnostic | version, ex. 5.30 | `u16_r/sw_vers/info` | Oui |
| Mise en service de la sonde | Diagnostic | date et heure | `u32_w/date_mes_orp/info` | Non |
| Version matérielle | Diagnostic | texte | `u8_r/hw_vers/info` | Non |
| Numéro de série | Diagnostic | texte | `s33_r/serial_num/info` | Non |

- Capteur « Bidon restant » et bouton « Bidon remplacé », comme sur le Phileo VP.

## Zelia VP

Électrolyseur au sel — préfixe `zelix`.

### Commandes

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Mode électrolyse | Sélecteur | 0 = Arrêt, 1 = Programmé, 2 = Auto, 3 = Régulé | `u8_w/mode_ely/info` | Oui |
| Mode choc | Interrupteur | 1 = marche, 0 = arrêt | `u8_w/mode_choc/info` | Oui |
| Mode hivernage | Interrupteur | 1 = marche, 0 = arrêt | `u8_w/winter_mode/info` | Oui |
| Dureté de l'eau | Sélecteur | 0 = Très douce, 1 = Douce, 2 = Plutôt douce, 3 = Plutôt dure, 4 = Dure, 5 = Très dure | `u8_w/water_hardness/info` | Oui |
| Puissance | Nombre | 0 à 100 %, pas 1 | `u8_w/power_ely/info` | Oui |
| Durée de production théorique | Nombre | 1 à 24 h, pas 1 | `u8_w/ely_duration_theo/info` | Oui |
| Durée du choc | Nombre | 1 à 24 h, pas 1 | `u8_w/choc_duration/info` | Oui |
| Température mini de production | Nombre | 10 à 25 °C, pas 0,5 (brut ÷ 10) | `u16_w/temp_min_off_ely/info` | Oui |
| Consigne redox | Nombre | 500 à 800 mV, pas 10 | `u16_w/consigne_orp/info` | Oui |

### Lectures

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Température de l'eau | Capteur | °C (brut ÷ 10) | `u16_r/value_temp/value` | Oui |
| Production de chlore | Capteur | g/h | `u8_r/prod_chlore/value` | Oui |
| État production | Capteur | 0 = Arrêt, 1 = Production, 2 = Inversion de polarité | `u8_r/prod_on/value` | Oui |
| Production active | Capteur binaire | actif si valeur > 0 | `u8_r/prod_on/value` | Oui |
| Débit | Capteur binaire | 1 = actif, 0 = inactif | `u8_r/flow_on/value` | Oui |
| Couverture fermée | Capteur binaire | 1 = actif, 0 = inactif | `u8_r/couv_on/value` | Oui |
| Conductivité | Capteur | mS/cm | `u16_r/value_cond/value` | Oui |
| Tension cellule | Diagnostic | V | `u16_r/voltage_ely/value` | Oui |
| Courant cellule | Diagnostic | A (brut ÷ 10) | `u16_r/current_ely/value` | Oui |
| Durée de production du jour | Capteur | min | `u16_r/ely_duration_in_minut/value` | Oui |
| Durée de production cible | Capteur | min | `u16_r/ely_duration_compensated/value` | Oui |
| Température interne | Diagnostic | °C (brut ÷ 10) | `u16_r/value_temp_int/value` | Oui |
| Défaut | Capteur binaire | actif si valeur > 0 | `u32_r/error/info` | Oui |
| Code erreur | Diagnostic | `OK` ou codes actifs (`E<n>`) | `u32_r/error/info` | Oui |
| Signal | Diagnostic | dBm | `i8_r/rssi/info` | Oui |
| Firmware | Diagnostic | version, ex. 5.30 | `u16_r/sw_vers/info` | Oui |
| Type de cellule (code) | Diagnostic | valeur brute | `u8_r/cell_type/value` | Non |
| Correction température (brut) | Diagnostic | valeur brute | `i8_w/temp_adjust/info` | Non |
| Précision température (code) | Diagnostic | valeur brute | `u8_w/temp_accuracy/info` | Non |
| Intervalle de rafraîchissement (brut) | Diagnostic | valeur brute | `u16_w/refresh/info` | Non |
| Source redox | Diagnostic | texte | `s44_w/source_orp/info` | Non |
| Mise en service | Diagnostic | date et heure | `u32_w/date_mes/info` | Oui |
| Cloud Vigipool | Capteur binaire | 1 = actif, 0 = inactif | `u8_r/server_on/info` | Oui |
| Version matérielle | Diagnostic | texte | `u8_r/hw_vers/info` | Oui |
| Numéro de série | Diagnostic | texte | `s33_r/serial_num/info` | Non |

- Choisir un mode d'électrolyse écrit aussi `mode_choc = 0` : cela arrête un choc en cours, comme dans l'appli.
- « Code erreur » : `OK`, ou la liste des codes actifs (`E3+E7`…), un code par bit du registre.

## Antea OX

Sonde redox — préfixe `anteaox`.

### Commandes

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Mode hivernage | Interrupteur | 1 = marche, 0 = arrêt | `u8_w/winter_mode/info` | Oui |
| Cible de calibration redox | Nombre | 200 à 900 mV, pas 10 | `u16_w/orp_calibration_target/info` | Non |
| Correction redox | Nombre | −200 à 200 mV, pas 1 | `i16_w/orp_adjust/info` | Non |

### Lectures

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Redox (ORP) | Capteur | mV | `u16_r/value_orp/value` | Oui |
| Débit | Capteur binaire | 1 = actif, 0 = inactif | `u8_r/flow_on/value` | Oui |
| Mise en service de la sonde | Diagnostic | date et heure | `u32_w/date_mes_orp/info` | Oui |
| Dernière mesure | Diagnostic | date et heure | `u32_w/date_mes/info` | Non |
| Défaut | Capteur binaire | actif si valeur > 0 | `u32_r/error/info` | Oui |
| Registre d'erreur | Diagnostic | `OK` ou liste des bits actifs | `u32_r/error/info` | Oui |
| Priorité (code) | Diagnostic | valeur brute | `u8_w/priority/info` | Non |
| Cloud Vigipool | Capteur binaire | 1 = actif, 0 = inactif | `u8_r/server_on/info` | Oui |
| Version matérielle | Diagnostic | texte | `u8_r/hw_vers/info` | Oui |
| Signal | Diagnostic | dBm | `i8_r/rssi/info` | Oui |
| Firmware | Diagnostic | version, ex. 5.30 | `u16_r/sw_vers/info` | Oui |
| Numéro de série | Diagnostic | texte | `s33_r/serial_num/info` | Non |

## Daisy pH

Dosage pH — préfixe `daisyph`.

### Commandes

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Consigne pH | Nombre | 6,8 à 7,6, pas 0,1 (brut ÷ 100) | `u16_w/consigne_ph/consigne` | Oui |
| Volume du bidon | Nombre | 0 à 50 L, pas 1 (brut ÷ 100) | `u16_w/vol_bac/info` | Oui |
| Dose max par jour | Nombre | 0 à 2 L, pas 0,1 (brut ÷ 100) | `u16_w/vol_max_24h/info` | Oui |

### Lectures

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Pompe doseuse | Capteur binaire | 1 = actif, 0 = inactif | `u8_r/inject_on/info` | Oui |
| Mode pH (code) | Diagnostic | valeur brute | `u8_r/mode_ph/info` | Oui |
| Injecté aujourd'hui | Capteur | L (brut ÷ 100) | `u16_r/vol_24h_inject/info` | Oui |
| Injecté total | Capteur | L (brut ÷ 100) | `u16_r/vol_tot_inject/info` | Oui |
| Signal | Diagnostic | dBm | `i8_r/rssi/info` | Oui |
| Firmware | Diagnostic | version, ex. 5.30 | `u16_r/sw_vers/info` | Oui |
| Numéro de série | Diagnostic | texte | `s33_r/serial_num/info` | Non |

- Capteur « Bidon restant » et bouton « Bidon remplacé », comme sur le Phileo VP.

## Daisy OX

Dosage chlore — préfixe `daisyox`.

### Commandes

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Consigne redox | Nombre | 500 à 700 mV, pas 50 | `u16_w/consigne_orp/consigne` | Oui |
| Volume du bidon | Nombre | 0 à 50 L, pas 1 (brut ÷ 100) | `u16_w/vol_bac/info` | Oui |
| Dose max par jour | Nombre | 0 à 2 L, pas 0,1 (brut ÷ 100) | `u16_w/vol_max_24h/info` | Oui |

### Lectures

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Redox (ORP) | Capteur | mV | `u16_r/value_orp/value` | Oui |
| Signal | Diagnostic | dBm | `i8_r/rssi/info` | Oui |
| Firmware | Diagnostic | version, ex. 5.30 | `u16_r/sw_vers/info` | Oui |
| Numéro de série | Diagnostic | texte | `s33_r/serial_num/info` | Non |

## Ofix VP

Sonde pH / redox / température — préfixe `ziphox`.

Aucune commande : module en lecture seule.

### Lectures

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| pH | Capteur | valeur brute (brut ÷ 100) | `u16_r/value_ph/value` | Oui |
| Redox (ORP) | Capteur | mV | `u16_r/value_orp/value` | Oui |
| Température de l'eau | Capteur | °C (brut ÷ 10) | `u16_r/value_temp/value` | Oui |
| Débit | Capteur binaire | 1 = actif, 0 = inactif | `u8_r/flow_on/value` | Oui |
| Signal | Diagnostic | dBm | `i8_r/rssi/info` | Oui |
| Numéro de série | Diagnostic | texte | `s33_r/serial_num/info` | Non |

## Lynx VP

Pompe doseuse — préfixe `lynx`.

Aucune commande : module en lecture seule.

### Lectures

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Injection | Capteur binaire | 1 = actif, 0 = inactif | `u8_r/inject_on/info` | Oui |
| Injecté aujourd'hui | Capteur | L (brut ÷ 100) | `u16_r/vol_24h_inject/info` | Oui |
| Injecté total | Capteur | L (brut ÷ 100) | `u16_r/vol_tot_inject/info` | Oui |
| Signal | Diagnostic | dBm | `i8_r/rssi/info` | Oui |
| Firmware | Diagnostic | version, ex. 5.30 | `u16_r/sw_vers/info` | Oui |
| Numéro de série | Diagnostic | texte | `s33_r/serial_num/info` | Non |

## Tild VP

Coffret filtration / éclairage — préfixe `tild`.

### Commandes

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Filtration | Interrupteur | 1 = marche, 0 = arrêt | `u16_w/filt_state/info` | Oui |
| Marche continue auxiliaire | Interrupteur | marche / arrêt (bit 0) | `u16_w/aux_conf/info` | Oui |
| Consigne de température | Nombre | 10 à 40 °C, pas 1 (brut ÷ 10) | `u16_w/consigne_temp/consigne` | Oui |
| Protection hors-gel | Sélecteur | 255 = Désactivé, 0 = 0 °C, 1 = 1 °C, 2 = 2 °C | `u8_w/frost_free/info` | Oui |
| Correction de la sonde | Nombre | −3 à 3 °C, pas 0,5 (brut ÷ 10) | `i8_w/temp_adjust/info` | Non |
| Éclairage | Lumière | marche / arrêt | `u8_w/light_state/info` | Oui |
| Couleur / séquence | Sélecteur | 0 = Blanc chaud, 1 = Blanc froid, 2 = Bleu, 3 = Lagon, 4 = Cyan, 5 = Violet, 6 = Magenta, 7 = Rose, 8 = Rouge, 9 = Orange, 10 = Vert, 11 = Favori, 16 = Séquence Dégradé, 17 = Séquence Arc-en-ciel, 18 = Séquence Parade, 19 = Séquence Techno, 20 = Séquence Horizon, 21 = Séquence Aléatoire, 22 = Séquence Magique | `u8_w/light_code/info` | Oui |
| Intensité de l'éclairage | Sélecteur | 0 = 25 %, 1 = 50 %, 2 = 75 %, 3 = 100 % | `u8_w/light_bright/info` | Oui |
| Vitesse des séquences | Sélecteur | 0 = Lente, 1 = Normale, 2 = Rapide | `u8_w/light_speed/info` | Oui |
| Éclairage pendant la filtration | Interrupteur | 1 = marche, 0 = arrêt | `u8_w/filt_light_force/info` | Oui |

### Lectures

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Température de l'eau | Capteur | °C (brut ÷ 10) | `u16_r/value_temp/value` | Oui |
| Statut filtration | Capteur | bits : 0 = Marche continue, 1 = Programme en cours, 2 = Hors-gel, 3 = Forcée par l'auxiliaire, 4 = Contact externe, 5 = Interrupteur du coffret sur OFF | `u16_w/filt_state/info` | Oui |
| Couverture fermée | Capteur binaire | 1 = actif, 0 = inactif | `u8_r/couv_on/value` | Oui |
| État auxiliaire | Capteur | 0 = Arrêt, 1 = Asservi à la filtration, 2 = Consigne de température atteinte, 3 = Sous la température mini, 4 = Démarrage imminent, 5 = Mesure redox incorrecte, 16 = Arrêt (code 16) | `u8_r/aux_state/value` | Oui |
| Type d'auxiliaire | Diagnostic | 1 = Aucun, 2 = Chauffage, 3 = Traitement, 4 = Surpresseur, 6 = Régulation Orp, 5 = Auxiliaire | `u8_w/aux_type/info` | Oui |
| Configuration auxiliaire | Diagnostic | bits : 0 = Marche continue, 1 = Asservi à la filtration, 2 = Force la filtration, 3 = Régulation par le Tild, 4 = Condition température mini, 5 = Condition consigne redox ; à 0 : 0 = Programme | `u16_w/aux_conf/info` | Oui |
| Température mini de l'auxiliaire | Diagnostic | °C (brut ÷ 10) | `u16_w/aux_min_temp/info` | Oui |
| Hystérésis auxiliaire (brut) | Diagnostic | valeur brute | `u8_w/aux_temp_hyst/info` | Non |
| Fin de la minuterie d'éclairage | Capteur | date et heure | `u32_w/light_timer/info` | Oui |
| Programme filtration | Capteur | résumé des créneaux + attributs | `s128_w/filt_sched/info` | Oui |
| Programme auxiliaire | Capteur | résumé des créneaux + attributs | `s44_w/aux_sched/info` | Oui |
| Programme éclairage | Capteur | résumé des créneaux + attributs | `s44_w/light_sched/info` | Oui |
| Registre d'erreur | Diagnostic | `OK` ou liste des bits actifs | `u32_r/error/info` | Oui |
| Mise en service | Diagnostic | date et heure | `u32_w/date_mes/info` | Oui |
| Version matérielle | Diagnostic | texte | `u8_r/hw_vers/info` | Oui |
| Signal | Diagnostic | dBm | `i8_r/rssi/info` | Oui |
| Firmware | Diagnostic | version, ex. 5.30 | `u16_r/sw_vers/info` | Oui |
| Numéro de série | Diagnostic | texte | `s33_r/serial_num/info` | Non |

- L'interrupteur « Filtration » affiche l'état réel de la pompe (`u8_r/flow_on`) et, à défaut, `filt_state`. La commande part sur `filt_state`, en `u16_w` ou `u8_w` selon ce que le coffret publie.
- « Marche continue auxiliaire » ne modifie que le bit 0 de `aux_conf` ; les autres bits sont conservés. Sans valeur connue de `aux_conf`, la commande est refusée.
- Les entités d'auxiliaire prennent le type configuré dans leur nom, par ex. « État auxiliaire (Chauffage) ».
- Programmes : l'état résume les créneaux (`P1 08:00-12:00 · P2 inactif`) ; les attributs `programmes` (jours, actif, thermorégulé, vitesse, créneaux) et `trame` donnent le détail. Lecture seule.

## Antea M

Coffret multifonction — préfixe `anteam`.

### Commandes

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Consigne redox | Nombre | 300 à 990 mV, pas 10 | `u16_w/consigne_orp/info` | Oui |
| Mode filtration | Sélecteur | 0 = OFF, 1 = ON, 2 = PROG, 3 = AUTO | `u8_w/filt_mode/info` | Oui |
| Mode éclairage | Sélecteur | 0 = OFF, 1 = ON, 2 = PROG, 3 = AUTO | `u8_w/light_mode/info` | Oui |
| Couleur / séquence | Sélecteur | 0 = Blanc chaud, 1 = Blanc froid, 2 = Bleu, 3 = Lagon, 4 = Cyan, 5 = Violet, 6 = Magenta, 7 = Rose, 8 = Rouge, 9 = Orange, 10 = Vert, 11 = Favori, 16 = Séquence Dégradé, 17 = Séquence Arc-en-ciel, 18 = Séquence Parade, 19 = Séquence Techno, 20 = Séquence Horizon, 21 = Séquence Aléatoire, 22 = Séquence Magique | `u8_w/light_code/info` | Oui |
| Intensité de l'éclairage | Sélecteur | 0 = 25 %, 1 = 50 %, 2 = 75 %, 3 = 100 % | `u8_w/light_bright/info` | Oui |
| Vitesse des séquences | Sélecteur | 0 = Lente, 1 = Normale, 2 = Rapide | `u8_w/light_speed/info` | Oui |
| Mode auxiliaire 1 | Sélecteur | 0 = OFF, 1 = ON, 2 = PROG, 3 = AUTO | `u8_w/aux1_mode/info` | Oui |
| Mode auxiliaire 2 | Sélecteur | 0 = OFF, 1 = ON, 2 = PROG, 3 = AUTO | `u8_w/aux2_mode/info` | Oui |

### Lectures

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Température | Capteur | °C (brut ÷ 10 si > 60) | `u16_r/value_temp/value` | Oui |
| Redox (ORP) | Capteur | mV | `u16_r/value_orp/value` | Oui |
| Filtration | Capteur binaire | actif si valeur > 0 | `u8_r/filt_state_m/value` | Oui |
| Éclairage | Capteur binaire | actif si valeur > 0 | `u8_r/light_state_m/value` | Oui |
| Auxiliaire 1 | Capteur binaire | actif si valeur > 0 | `u8_r/aux1_state/value` | Oui |
| Type d'auxiliaire 1 | Diagnostic | 0 = Auxiliaire, 1 = Traitement, 2 = Chauffage, 3 = Surpresseur, 4 = Traitement Orp | `u8_w/aux1_type/info` | Oui |
| Auxiliaire 2 | Capteur binaire | actif si valeur > 0 | `u8_r/aux2_state/value` | Oui |
| Signal | Diagnostic | dBm | `i8_r/rssi/info` | Oui |
| Numéro de série | Diagnostic | texte | `s33_r/serial_num/info` | Non |

- Les entités de l'auxiliaire 1 prennent le type configuré dans leur nom, par ex. « Mode auxiliaire 1 (Traitement) ».

## Antea VS

Pompe à vitesse variable — préfixe `anteavs`.

### Commandes

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Mode filtration | Sélecteur | 0 = OFF, 1 = ON, 2 = PROG, 3 = AUTO | `u8_w/filt_mode/info` | Oui |

### Lectures

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Vitesse de filtration | Capteur | 0 = Arrêt, 1 = Éco, 2 = Normale, 3 = Turbo, 4 = Vitesse 4, 129 = Éco, 130 = Normale, 131 = Turbo, 132 = Vitesse 4 | `u8_w/filt_speed/info` | Oui |
| Registre d'erreur | Diagnostic | `OK` ou liste des bits actifs | `u32_r/error/info` | Oui |
| Mode skimmer | Capteur | valeur brute | `u8_w/filt_skim/info` | Oui |
| Identifiant pompe | Diagnostic | valeur brute | `u16_w/pump_id/info` | Oui |
| Configuration relais / vitesse | Diagnostic | valeur brute | `u16_w/pump_conf/info` | Oui |
| Signal | Diagnostic | dBm | `i8_r/rssi/info` | Oui |
| Firmware | Diagnostic | version, ex. 5.30 | `u16_r/sw_vers/info` | Oui |
| Numéro de série | Diagnostic | texte | `s33_r/serial_num/info` | Non |

- Vitesse de filtration : les codes 129, 130 et 131 (vitesse forcée depuis l'appli) s'affichent Éco, Normale, Turbo, avec l'attribut `forcee`. Non commandable : les valeurs d'écriture ne sont pas confirmées.

## VigiBrio

Projecteur — préfixe `x312`.

### Commandes

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Projecteur | Lumière | marche / arrêt, luminosité 0 à 100 % | `u8_w/x3_state/info` | Oui |
| Projecteur — luminosité | Lumière | 0 à 100 % | `u8_w/x3_bright/info` | Oui |
| Vitesse des effets | Nombre | 50 à 150 %, pas 50 | `u8_w/x3_speed/info` | Oui |
| Minuterie | Nombre | 0 à 1485 min, pas 15 | `u32_w/light_timer/info` | Oui |

### Lectures

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Ambiance | Capteur | texte | `s128_w/x3_color/info` | Oui |
| Signal | Diagnostic | dBm | `i8_r/rssi/info` | Oui |
| Firmware | Diagnostic | version, ex. 5.30 | `u16_r/sw_vers/info` | Oui |
| Numéro de série | Diagnostic | texte | `s33_r/serial_num/info` | Non |

- La luminosité du projecteur se règle de 0 à 100 % sur l'entité lumière.

## VigiW@tt

Compteur électrique — préfixe `vigiwatt`.

Aucune commande : module en lecture seule.

### Lectures

| Entité | Type | Valeurs | Topic | Activée |
| --- | --- | --- | --- | --- |
| Puissance | Capteur | W | `u32_r/watt_ind/value` | Oui |
| Courant | Capteur | A (brut ÷ 10) | `u16_r/amp/value` | Oui |
| Tension | Capteur | V | `u8_r/volt/value` | Oui |
| Fréquence | Capteur | Hz | `u8_r/freq/value` | Oui |
| Facteur de puissance | Capteur | % | `u8_r/pf/value` | Oui |
| N° compteur | Diagnostic | texte | `u32_r/meter_sn/info` | Oui |
| Firmware compteur | Diagnostic | texte | `s33_r/meter_sw/info` | Oui |
| Signal | Diagnostic | dBm | `i8_r/rssi/info` | Oui |
| Numéro de série | Diagnostic | texte | `s33_r/serial_num/info` | Non |

## Autre module

Module sans table (Tild RC, nouveau produit CCEI) : aucune commande.

| Champ reçu | Entité créée | Valeurs |
| --- | --- | --- |
| `value_temp` | Température (capteur) | °C (brut ÷ 10 si > 60) |
| `value_ph` | pH (capteur) | valeur brute (brut ÷ 100) |
| `value_orp` | Redox (ORP) (capteur) | mV |
| `consigne_ph` | Consigne pH (capteur) | valeur brute (brut ÷ 100) |
| `consigne_orp` | Consigne redox (capteur) | mV |
| `vol_24h_inject` | Injecté aujourd'hui (capteur) | L (brut ÷ 100) |
| `vol_tot_inject` | Injecté total (capteur) | L (brut ÷ 100) |
| `flow_on` | Débit (capteur binaire) | 1 = actif, 0 = inactif |
| `inject_on` | Injection (capteur binaire) | 1 = actif, 0 = inactif |
| `filt_state` | Filtration (capteur binaire) | 1 = actif, 0 = inactif |
| `light_state` | Éclairage (capteur binaire) | 1 = actif, 0 = inactif |
| `rssi` | Signal (capteur) | dBm |
| `sw_vers` | Firmware (capteur) | version, ex. 5.30 |
| `hw_vers` | Version matérielle (capteur) | texte |
| `serial_num` | Numéro de série (capteur) | texte |
| `error` | Registre d'erreur (capteur) | `OK` ou liste des bits actifs |

Tout autre topic devient un capteur brut nommé `<nom> (<qualificatif>)`. Les diagnostics de l'intégration listent tous les topics reçus, pour cartographier le module.
