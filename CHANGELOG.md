# Changelog

## 0.18.0b1
Version bêta : quatre nouveautés reprises après comparaison avec l'intégration publiée par CCEI. Le suivi d'adresse et les commandes du VigiBrio n'ont pas encore été essayés sur du matériel réel.
- **Changer l'adresse de la centrale** sans rien perdre : *Paramètres → Appareils et services → Vigipool Local → ⋮ → Reconfigurer*. Les entités et leur historique sont conservés. Une adresse qui ne relaie aucun de vos modules (une autre installation) est refusée.
- **Suivi de l'adresse IP** : quand la centrale reste injoignable plus de 2 minutes, l'intégration analyse son réseau (/24) et ceux de Home Assistant, sur le port MQTT, pour la retrouver par ses modules. Trouvée ailleurs, l'adresse est mise à jour et l'intégration se recharge. Les recherches s'espacent ensuite (5 min, 10 min… 6 h au plus), pour une piscine coupée l'hiver. Se désactive dans **Configurer** → « Suivre l'adresse IP de la centrale ».
- **VigiBrio** : le projecteur se pilote en **couleur** (sélecteur de couleur) et propose les **8 séquences** de CCEI comme effets (Arc-en-ciel, Fun, Océan, Flamme, Parade, Élégant, Horizon, Psyche). Le capteur « Ambiance » affiche le nom de la séquence au lieu de sa trame. Format repris des modèles et du plugin Jeedom de CCEI.
- **Noms des entités en anglais** quand Home Assistant n'est pas en français (« Consigne pH » → « pH setpoint »). En français rien ne change, et les identifiants des entités existantes sont conservés. Les valeurs (modes, statuts, couleurs) restent en français.
- **Configurer** s'ouvre même quand aucun module n'a encore été vu.

## 0.17.2
- **Correction** : l'avertissement « calls device_registry.async_get_device, which is deprecated » ne s'affiche plus dans le journal. L'intégration utilise la nouvelle recherche d'appareil de Home Assistant (l'ancienne sera supprimée en 2027.8).
- ⚠️ Home Assistant **2026.8 ou plus récent** est maintenant requis.

## 0.17.1
- Tild VP : couverture fermée, le coffret n'allume pas l'éclairage (comme dans l'appli CCEI). L'éclairage passait à « allumé » puis retombait sans explication, et la minuterie revenait à 0. L'intégration refuse maintenant la commande avec un message clair : **« Ouvrez la couverture : le Tild n'allume pas l'éclairage quand elle est fermée »**. Éteindre et annuler la minuterie restent possibles.

## 0.17.0
- **Correction** : les minuteries (éclairage du Tild VP) remplissaient le journal de Home Assistant d'erreurs « calls async_write_ha_state from a thread other than the event loop », toutes les 30 secondes. Le rafraîchissement se fait maintenant dans la boucle principale.
- Dosage (Phileo VP, Oxeo VP, Daisy) : nouveau nombre **« Bidon restant (réglage) »**, qui écrit directement les litres restants dans le module. Utile pour un bidon entamé ; « Bidon remplacé » continue de remettre la taille complète.
- **« Défaut »**, **« Dose max journalière atteinte »** et **« Mesure redox invalide »** passent en catégorie diagnostic, comme « Registre d'erreur ». Ils sortent des tableaux de bord générés automatiquement ; leurs identifiants ne changent pas.
- Tild VP : l'interrupteur « Marche continue » devient **« Marche continue filtration »**. Seul le nom change.

## 0.16.0
Bidon des modules de dosage (Phileo VP, Oxeo VP, Daisy) : `vol_bac` n'est pas la taille du bidon mais **ce qu'il reste**, décompté par le module.
- **« Bidon restant »** lit maintenant directement cette valeur du module, au lieu d'un calcul fait par Home Assistant.
- **« Volume du bidon »** devient la taille de votre bidon, gardée dans Home Assistant : elle n'est plus envoyée au module. ⚠️ Vérifiez-la après la mise à jour (elle reprend l'ancienne valeur, qui était en fait le restant).
- **« Bidon remplacé »** remet le restant du module à la valeur de « Volume du bidon ».
- Les identifiants des trois entités ne changent pas. Le Daisy OX gagne le capteur et le bouton.

## 0.15.0
Tild VP : options de l'auxiliaire, d'après les bits de `aux_conf` relevés sur un coffret réel.
- Nouvel interrupteur **« Auxiliaire asservi à la filtration »** (option de l'appli).
- « L'auxiliaire force la filtration » devient **« Forcer la filtration par l'auxiliaire »**, comme dans l'appli.
- Trois interrupteurs désactivés par défaut : « Auxiliaire régulé par le Tild », « Auxiliaire : condition température mini », « Auxiliaire : condition consigne redox ».
- Chaque interrupteur ne change que son réglage ; les autres options de l'auxiliaire sont conservées.

## 0.14.0
- Tild VP : le **programme d'éclairage** est décodé (il affichait « Format inconnu »). Pour chaque programme : actif ou non, jours, couleur ou séquence, intensité, vitesse, heure de début, durée et heure de fin. Exemple d'état : « P1 19:00-21:00 Bleu · P2 inactif ».
- Format repris du plugin Jeedom de CCEI. Lecture seule pour l'instant : l'action `set_schedule` continue de refuser ce programme.

## 0.13.0
Tild VP, après comparaison avec [kalhimeo/ha-tild-vp](https://github.com/kalhimeo/ha-tild-vp) (tous ses topics sont couverts).
- Nouveau capteur **« Débit »** (détecteur de débit du coffret), comme sur le Phileo VP et le Zelia VP.
- Nouveau capteur **« Auxiliaire en marche »** : la sortie auxiliaire est réellement alimentée.
- Nouvel interrupteur **« L'auxiliaire force la filtration »** (réglage de l'appli, les autres réglages de l'auxiliaire sont conservés).
- « Filtration en marche » tient aussi compte du statut de filtration : allumé si du débit est détecté ou si une cause de marche est active, éteint si l'interrupteur du coffret est sur OFF.

## 0.12.2
- Tild VP : la « Minuterie d'éclairage » revient à un réglage par quarts d'heure, comme dans l'appli.

## 0.12.1
- Tild VP : la « Minuterie d'éclairage » se règle à la minute près (au lieu de quarts d'heure).

## 0.12.0
Tild VP.
- L'interrupteur « Filtration » devient **« Marche continue »**, comme dans l'appli : il n'est allumé que si la marche continue est demandée, plus quand la pompe tourne sur programme. ⚠️ À adapter dans les automatisations qui s'en servaient pour savoir si la pompe tourne.
- Nouveau capteur **« Filtration en marche »** : la pompe tourne, quelle qu'en soit la cause (programme, marche continue, hors-gel, auxiliaire…).
- Nouvelle commande **« Minuterie d'éclairage »** (0 à 24 h, par quarts d'heure) : comme dans l'appli, elle allume l'éclairage et l'éteint au bout du temps choisi ; elle affiche le temps restant. 0 annule la minuterie sans éteindre.
- « Fin de la minuterie d'éclairage » affiche l'heure d'extinction (« 21:30 », « demain 01:15 ») ou **« Aucune »** au lieu de « Inconnu ».
- « État auxiliaire » devient **« Statut auxiliaire »**, comme « Statut filtration ».

## 0.11.0
Oxeo VP, ajusté sur la notice CCEI (MPNT0466) et le plugin Jeedom de CCEI.
- Nouveau capteur **« Mesure redox invalide »** : allumé quand le redox sort de 100–900 mV, où l'Oxeo arrête d'injecter (il y voit un défaut de sonde).
- **Dose max par jour** réglable jusqu'à 5 L (au lieu de 3 L), **volume du bidon** de 0 à 50 L (au lieu de 1 à 60 L), comme sur l'appareil.
- **Cible de calibration redox** limitée à 550–750 mV, comme dans l'appli. **Correction redox** affichée en mV (lecture seule).
- **Priorité pH**, **Mode hivernage** et **Mode spa** sont activés par défaut : chaque module a son propre interrupteur, les autres suivent d'eux-mêmes. Sur une installation existante, ces entités restent désactivées : les activer dans la fiche de l'Oxeo VP.

## 0.10.0
- Tild VP : l'entité « Éclairage » devient une lumière Home Assistant complète. Les couleurs et séquences sont ses **effets** et les 4 niveaux d'intensité sa **luminosité** (25, 50, 75, 100 %, au niveau le plus proche). Elle se pilote donc depuis la fiche de la lumière, les commandes vocales, les scènes ou `light.turn_on` (`effect: Lagon`, `brightness_pct: 75`).
- Choisir un effet ou une luminosité allume l'éclairage s'il est éteint. Les sélecteurs « Couleur / séquence », « Intensité » et « Vitesse des séquences » restent disponibles.

## 0.9.0
- Tild VP et Zelia VP : le capteur « Couverture fermée » devient « Couverture » et affiche **Ouverte / Fermée** au lieu de Activé / Désactivé.
- ⚠️ Son état s'inverse : `on` = ouverte, `off` = fermée (classe « ouverture » de Home Assistant). À adapter dans les automatisations qui testaient `on` pour « fermée ». L'identifiant de l'entité ne change pas.
- Tild VP : « Éclairage pendant la filtration » devient « Forcer la filtration pendant l'éclairage », le nom de l'appli. Activé, allumer l'éclairage lance aussi la filtration. Seul le nom change.

## 0.8.0
- Tild VP : les programmes hebdomadaires de filtration et d'auxiliaire se modifient depuis Home Assistant avec la nouvelle action `vigipool_local.set_schedule` : actif ou non, jours, créneaux (3 au maximum, par quarts d'heure), et pour la filtration vitesse et thermorégulation. Seul le programme visé change ; ce qui n'est pas précisé est conservé.
- L'action refuse d'écrire si la trame actuelle n'est pas entièrement comprise (c'est le cas du programme d'éclairage, d'un autre format) ou si une valeur est invalide.
- Format d'écriture repris des automatisations de [kalhimeo/ha-tild-vp](https://github.com/kalhimeo/ha-tild-vp), utilisées sur un Tild VP réel ; l'action elle-même n'a pas encore été essayée sur un coffret : retours bienvenus.

## 0.7.4
- Phileo VP et Oxeo VP : « Injecté total » est lu en litres entiers (67 = 67 L). Il était divisé par 100 et affichait 0,67 L. Le suivi « Bidon restant » est recalé automatiquement sur la nouvelle échelle, sans perdre la date du dernier remplacement.
- À savoir : le capteur passe d'un coup à une valeur cent fois plus grande ; les statistiques longue durée de Home Assistant comptent ce saut comme une injection le jour de la mise à jour. « Bidon restant » évolue désormais par pas de 1 L, la résolution du compteur du module.

## 0.7.3
- Antea VS : le sélecteur devient « Vitesse de la pompe » et pilote `filt_speed` : Automatique, Éco, Normal, Boost (noms de l'appli). Il restait « inconnu », le module ne publiant pas `filt_mode`. Une vitesse choisie est forcée (129 à 131) ; « Automatique » rend la main à l'Antea VS.
- Antea VS : le capteur « Vitesse de filtration » reprend les noms de l'appli (Normal, Boost au lieu de Normale, Turbo). À adapter dans les automatisations qui testent ces états.
- Antea VS : « Mode skimmer » devient un interrupteur. L'ancien capteur du même nom est retiré automatiquement.
- Valeurs de commande reprises de [kalhimeo/ha-tild-vp](https://github.com/kalhimeo/ha-tild-vp), pas encore essayées ici sur un module réel : retours bienvenus.

## 0.7.2
Tables vérifiées sur une capture MQTT réelle d'un Tild VP, d'un Antea VS, d'un Phileo VP et d'un Oxeo VP.
- Antea VS : le sélecteur « Mode filtration » est désactivé par défaut, car le module réel ne publie pas `filt_mode` (il restait « indisponible »). Ajout de la liaison cloud, de la version matérielle et de la date de mise en service.
- Tild VP : interrupteur « Mode hivernage », capteur « Coucher du soleil », consigne redox de l'auxiliaire « Régulation Orp » (désactivée), liaison cloud. Codes bruts désactivés par défaut : type d'éclairage, coupure éclairage, contre-lavage, intervalle d'entretien, précision température.
- Oxeo VP : mode spa, mode redox (code), cible de calibration redox, correction redox en lecture seule — désactivés par défaut. Liaison cloud et date de mise en service.
- Phileo VP, Oxeo VP, Daisy, Lynx : « Injecté aujourd'hui » lu aussi sous le qualificatif `value`.
- Capteurs « Source » (`source_temp`, `source_ph`, `source_orp`) lus sous le qualificatif `source` des coffrets réels, comme sous `info` (Zelia) — désactivés par défaut.
- Tous les modules testés : capteurs « Identifiant de modèle » et « Liaison MQTT », désactivés par défaut. L'identifiant de modèle est le premier octet du numéro de série.
- Tests : captures réelles des quatre modules ajoutées comme fixtures.

## 0.7.1
- Phileo VP : « Mode pH » affiché en clair (pH- / pH+) au lieu du code.
- Oxeo VP : interrupteurs « Priorité pH » et « Mode hivernage », date de mise en service de la sonde, version matérielle et numéro de série — désactivés par défaut.
- Antea VS : registre d'erreur ; « Vitesse de filtration » en clair (Arrêt, Éco, Normale, Turbo), y compris quand la vitesse est forcée depuis l'appli (129 → Éco, 130 → Normale, 131 → Turbo ; attribut `forcee`).

## 0.7.0
Les nouveautés Tild VP n'ont pas encore été testées sur un coffret réel : retours bienvenus dans les issues.
- Tild VP : `filt_state` est lu en `u16_w` (coffrets réels) comme en `u8_w` (modèles CCEI), et la commande part sur le type réellement publié. L'interrupteur « Filtration » pouvait auparavant envoyer sa commande sur un topic ignoré par le coffret.
- Tild VP : le capteur « Statut filtration » décode les causes de marche (programme, marche continue, forçage par l'auxiliaire, interrupteur du coffret sur OFF…).
- Tild VP : l'interrupteur « Auxiliaire » devient « Marche continue auxiliaire », ce que fait réellement le bit 0 de `aux_conf` ; capteur « Configuration auxiliaire » décodé.
- Tild VP : consigne de température (PAC / chauffage), protection hors-gel, éclairage pendant la filtration, fin de la minuterie d'éclairage, température mini de l'auxiliaire, registre d'erreur, firmware, version matérielle, date de mise en service. Correction de la sonde et hystérésis désactivées par défaut.
- Tild VP : programmes hebdomadaires de filtration, d'auxiliaire et d'éclairage décodés en lecture seule (créneaux, jours, vitesse dans les attributs).
- Tous les modules : firmware affiché comme dans l'appli (1328 → 5.30), aussi dans la fiche de l'appareil.
- Valeurs signées (`i8`, `i16`) correctement lues quand le module les publie non signées.
- Crédits : relevés du Tild VP et format des programmes par [kalhimeo/ha-tild-vp](https://github.com/kalhimeo/ha-tild-vp).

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
