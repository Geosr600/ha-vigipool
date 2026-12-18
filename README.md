<p align="center"><img src="docs/logo.png" alt="Vigipool Local" width="420"></p>

# Vigipool Local pour Home Assistant

[![Release](https://img.shields.io/github/v/release/Geosr600/ha-vigipool)](https://github.com/Geosr600/ha-vigipool/releases)
[![Téléchargements](https://img.shields.io/github/downloads/Geosr600/ha-vigipool/total?label=t%C3%A9l%C3%A9chargements)](https://github.com/Geosr600/ha-vigipool/releases)
[![HACS](https://img.shields.io/badge/HACS-d%C3%A9p%C3%B4t%20personnalis%C3%A9-41BDF5)](https://hacs.xyz)

Intégration Home Assistant pour les équipements piscine **Vigipool (CCEI)**, en **MQTT local** — sans cloud, sans bridge Mosquitto.

Dans l'univers Vigipool, un seul appareil est connecté au Wi-Fi : la **centrale**. Il embarque un broker MQTT (port 1883, sans authentification) qui relaie aussi les modules associés. L'intégration se connecte à ce broker, **détecte automatiquement chaque module** et crée un appareil par module.

| Module | Préfixe MQTT | Prise en charge |
|---|---|---|
| Phileo VP (régulation pH) | `phileox` | pH, consigne, mode (pH- / pH+), pompe, débit, volumes injectés, bidon, dose max, défauts, modes spa/hivernage, calibration, dates de mise en service, liaison cloud |
| Zelia VP (électrolyseur) | `zelix` | température, production, mode, choc, puissance, durées, dureté de l'eau, conductivité, courant/tension, défauts, type de cellule, liaison cloud |
| Antea OX (sonde redox) | `anteaox` | ORP, débit, hivernage, calibration, date de mise en service, défauts, liaison cloud |
| Oxeo VP (chlore liquide) | `oxeox` | ORP, mesure invalide, consigne, pompe, volumes, défauts, priorité pH, mode spa, hivernage, date de mise en service de la sonde, version matérielle, numéro de série |
| Tild VP | `tild` | température, filtration (état réel de la pompe, statut décodé), auxiliaire (type, état, configuration, marche continue), consigne de température, hors-gel, couverture, éclairage, couleur / séquence, intensité, vitesse, filtration forcée pendant l'éclairage, minuterie d'éclairage, programmes hebdomadaires de filtration / auxiliaire / éclairage (lecture seule), registre d'erreur |
| Ofix VP | `ziphox` | pH, ORP, température, débit |
| Daisy pH / Daisy OX | `daisyph` / `daisyox` | consignes, injection, volumes, bidon, dose max |
| Antea M | `anteam` | température, ORP, consigne, modes et états filtration/éclairage/aux, couleur / séquence, type d'auxiliaire |
| Antea VS | `anteavs` | mode de filtration, vitesse de la pompe en clair (Arrêt, Éco, Normale, Turbo, forcée ou non), skimmer, registre d'erreur |
| Lynx VP | `lynx` | injection, volumes |
| VigiBrio | `x312` | projecteur (on/off, luminosité, couleur, 8 séquences), vitesse, minuterie |
| VigiW@tt | `vigiwatt` | puissance, courant, tension, fréquence, facteur de puissance |
| Autre module (Tild RC…) | `<type>` | catalogue générique (température, pH, ORP, débit, signal…) + **capteurs bruts** pour le reste |

📖 **[Détail des commandes et des mesures de chaque module](docs/MODULES.md)**

Phileo VP, Zelia VP et Antea OX ont été vérifiés sur du matériel réel. Les tables du Tild VP, de l'Oxeo VP et de l'Antea VS s'appuient sur les relevés de [kalhimeo](https://github.com/kalhimeo) ([ha-tild-vp](https://github.com/kalhimeo/ha-tild-vp)), qui les teste sur ses propres équipements : les retours sont bienvenus dans les [issues](https://github.com/Geosr600/ha-vigipool/issues). Les autres tables viennent des modèles et du plugin Jeedom publiés par CCEI ([developer-ccei-pool](https://github.com/developer-ccei-pool)).

Les réglages peu courants ou dont l'échelle n'est pas confirmée (calibrations, correction de sonde, valeurs brutes, compléments Oxeo VP) sont créés **désactivés** : ils s'activent dans la fiche de l'appareil. Le firmware s'affiche comme dans l'appli Vigipool (par ex. 5.30).

## Installation (HACS)

**En un clic** (ouvre votre Home Assistant) :

[![Ouvrir dans HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Geosr600&repository=ha-vigipool&category=integration)

Puis, après le redémarrage :

[![Ajouter l'intégration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=vigipool_local)

**Ou à la main :**

1. HACS → ⋮ → *Dépôts personnalisés* → `https://github.com/Geosr600/ha-vigipool`, catégorie **Intégration**.
2. Installer **Vigipool Local**, redémarrer Home Assistant.
3. *Paramètres → Appareils et services → Ajouter une intégration → Vigipool Local*.
4. Choisir :
   - **Recherche automatique** : analyse le port 1883 des réseaux de Home Assistant (modifiable, par ex. ajouter `192.168.20.0/24` si la centrale est sur un autre VLAN), puis ne garde que les brokers qui publient des topics Vigipool — Mosquitto, Zigbee2MQTT, etc. sont ignorés ;
   - **Saisie de l'adresse IP** de la centrale (IP fixe conseillée), port `1883`.

Home Assistant doit pouvoir joindre `IP_centrale:1883` (attention aux règles inter-VLAN).

Une dernière étape permet de décocher, module par module, les entités dont vous ne voulez pas. Ce choix reste modifiable via **Configurer** sur l'intégration ; le nom de chaque entité se change dans ses paramètres.

Les noms des entités sont en français si Home Assistant est en français, en anglais sinon.

### Si la centrale change d'adresse IP

- **Automatiquement** : quand la centrale reste injoignable plus de 2 minutes, l'intégration analyse son réseau et ceux de Home Assistant (port MQTT) et la retrouve par ses modules. Les recherches s'espacent ensuite, jusqu'à une toutes les 6 heures. Pour l'éviter : **Configurer** → décocher « Suivre l'adresse IP de la centrale ».
- **À la main** : ⋮ → **Reconfigurer** sur l'intégration, puis saisir la nouvelle adresse.

Dans les deux cas, les entités et leur historique sont conservés.

## Mise en service Vigipool (rappel)

Lors de la première mise sous tension, n'appuyer que sur le bouton de l'appareil choisi comme centrale (ordre conseillé par CCEI : Tild VP > Ofix VP > Phileo/Oxeo VP > Zelia VP). Les autres modules se rattachent à lui et apparaissent dans l'appli sous *Mon compte*.

## Protocole

```
<type>_<MAC12>/<dtype>_<r|w>/<nom>/<qualificatif>/reported   ← lecture
<type>_<MAC12>/<dtype>_<r|w>/<nom>/<qualificatif>/desired    → écriture (types *_w)
```

Exemple : `phileox_A0B765F996AC/u16_r/value_ph/value/reported` → `728` (pH 7,28).

Les valeurs 65534/65535 signifient « invalide / non configuré » et sont ignorées sur les mesures et consignes.

Les programmes hebdomadaires du Tild VP (`filt_sched`, `aux_sched`, `light_sched`) sont des trames hexadécimales : nombre de programmes, puis pour chacun les jours (bit 7 = actif, bit 0 = dimanche … bit 6 = samedi), thermorégulé, vitesse, nombre de créneaux et les créneaux en quarts d'heure. L'intégration les affiche décodés, sans les modifier.

Les **diagnostics** de l'intégration (*Télécharger les diagnostics*) contiennent tous les topics vus par module — pratique pour cartographier un nouveau module.


## Crédits

Relevés sur matériel réel du Tild VP (types de données, bits de `filt_state` / `aux_conf`, format des programmes), de l'Oxeo VP et de l'Antea VS (codes de vitesse) : [kalhimeo/ha-tild-vp](https://github.com/kalhimeo/ha-tild-vp).

Merci à [kalhimeo](https://github.com/kalhimeo), qui a participé à la mise au point de l'intégration et réalisé les tests sur ces équipements (Tild VP, Oxeo VP, Antea VS).

Tables de points adaptées de projets sous licence MIT :
- [TomTuTHub/tomtut-pool-dosing-vigipool](https://github.com/TomTuTHub/tomtut-pool-dosing-vigipool) (Phileo VP / Oxeo VP)
- [echavet/vigipool](https://github.com/echavet/vigipool) (Zelia VP)

Projet communautaire, non affilié à CCEI / Vigipool. Le logo est une création originale du projet, sans lien avec les marques de CCEI.
