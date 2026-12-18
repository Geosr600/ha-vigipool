"""English entity names (no Home Assistant imports).

The tables in points.py carry the French name of every entity. Home
Assistant set to French shows them as they are; any other language gets the
English name below. The names are not in translations/*.json because
`translation_key` is the stable key the Lovelace card looks entities up by,
and one key can carry a different name from one module to the next
("current": cell current on a Zelia VP, mains current on a VigiW@tt).
"""

from __future__ import annotations

NAMES_EN: dict[str, str] = {
    # Water treatment
    "pH": "pH",
    "Consigne pH": "pH setpoint",
    "Pompe doseuse": "Dosing pump",
    "Débit": "Flow",
    "Injecté aujourd'hui": "Injected today",
    "Injecté total": "Injected total",
    "Bidon restant": "Tank remaining",
    "Bidon restant (réglage)": "Tank remaining (setting)",
    "Volume du bidon": "Tank size",
    "Bidon remplacé": "Tank replaced",
    "Dose max par jour": "Max daily dose",
    "Dose max journalière atteinte": "Max daily dose reached",
    "Défaut": "Fault",
    "Registre d'erreur": "Error register",
    "Mode pH": "pH mode",
    "Mode pH (code)": "pH mode (code)",
    "Mode spa": "Spa mode",
    "Mode hivernage": "Winterization mode",
    "Cible de calibration pH": "pH calibration target",
    "Correction pH (brut)": "pH correction (raw)",
    "Mise en service de la sonde": "Probe commissioning",
    "Source pH": "pH source",
    "Redox (ORP)": "ORP",
    "Consigne redox": "ORP setpoint",
    "Mesure redox invalide": "ORP reading invalid",
    "Priorité pH": "pH priority",
    "Mode redox (code)": "ORP mode (code)",
    "Cible de calibration redox": "ORP calibration target",
    "Correction redox": "ORP correction",
    "Source redox": "ORP source",
    "Injection": "Injection",
    # Common diagnostics
    "Signal Wi-Fi": "Wi-Fi signal",
    "Signal": "Signal",
    "Firmware": "Firmware",
    "Mise en service": "Commissioning",
    "Cloud Vigipool": "Vigipool cloud",
    "Version matérielle": "Hardware version",
    "Numéro de série": "Serial number",
    "Identifiant de modèle": "Model ID",
    "Liaison MQTT": "MQTT link",
    # Zelia VP
    "Température de l'eau": "Water temperature",
    "Production de chlore": "Chlorine production",
    "État production": "Production state",
    "Production active": "Production running",
    "Couverture": "Cover",
    "Conductivité": "Conductivity",
    "Tension cellule": "Cell voltage",
    "Courant cellule": "Cell current",
    "Durée de production du jour": "Production time today",
    "Durée de production cible": "Target production time",
    "Température interne": "Internal temperature",
    "Mode électrolyse": "Electrolysis mode",
    "Mode choc": "Shock mode",
    "Dureté de l'eau": "Water hardness",
    "Puissance": "Power",
    "Durée de production théorique": "Theoretical production time",
    "Durée du choc": "Shock mode duration",
    "Température mini de production": "Minimum production temperature",
    "Code erreur": "Error code",
    "Type de cellule (code)": "Cell type (code)",
    "Correction température (brut)": "Temperature correction (raw)",
    "Précision température (code)": "Temperature precision (code)",
    "Intervalle de rafraîchissement (brut)": "Refresh interval (raw)",
    "Dernière mesure": "Last measurement",
    "Priorité (code)": "Priority (code)",
    # Tild VP
    "Marche continue filtration": "Filtration continuous run",
    "Filtration en marche": "Filtration running",
    "Statut filtration": "Filtration status",
    "Marche continue auxiliaire": "Auxiliary continuous run",
    "Auxiliaire asservi à la filtration": "Auxiliary tied to filtration",
    "Forcer la filtration par l'auxiliaire": "Auxiliary forces filtration",
    "Auxiliaire régulé par le Tild": "Auxiliary regulated by the Tild",
    "Auxiliaire : condition température mini": "Auxiliary: minimum temperature condition",
    "Auxiliaire : condition consigne redox": "Auxiliary: ORP setpoint condition",
    "Auxiliaire en marche": "Auxiliary running",
    "Statut auxiliaire": "Auxiliary status",
    "Type d'auxiliaire": "Auxiliary type",
    "Configuration auxiliaire": "Auxiliary configuration",
    "Consigne de température": "Temperature setpoint",
    "Température mini de l'auxiliaire": "Auxiliary minimum temperature",
    "Hystérésis auxiliaire (brut)": "Auxiliary hysteresis (raw)",
    "Protection hors-gel": "Frost protection",
    "Correction de la sonde": "Probe correction",
    "Éclairage": "Lighting",
    "Couleur / séquence": "Colour / sequence",
    "Intensité de l'éclairage": "Lighting intensity",
    "Vitesse des séquences": "Sequence speed",
    "Forcer la filtration pendant l'éclairage": "Force filtration while lighting",
    "Fin de la minuterie d'éclairage": "Lighting timer end",
    "Minuterie d'éclairage": "Lighting timer",
    "Programme filtration": "Filtration schedule",
    "Programme auxiliaire": "Auxiliary schedule",
    "Programme éclairage": "Lighting schedule",
    "Coucher du soleil": "Sunset",
    "Type d'éclairage (code)": "Lighting type (code)",
    "Coupure éclairage (brut)": "Lighting cut-off (raw)",
    "Contre-lavage (code)": "Backwash (code)",
    "Intervalle d'entretien filtration (brut)": "Filtration service interval (raw)",
    "Source température": "Temperature source",
    # Antea M / Antea VS
    "Température": "Temperature",
    "Mode filtration": "Filtration mode",
    "Filtration": "Filtration",
    "Mode éclairage": "Lighting mode",
    "Mode auxiliaire 1": "Auxiliary 1 mode",
    "Auxiliaire 1": "Auxiliary 1",
    "Type d'auxiliaire 1": "Auxiliary 1 type",
    "Mode auxiliaire 2": "Auxiliary 2 mode",
    "Auxiliaire 2": "Auxiliary 2",
    "Vitesse de la pompe": "Pump speed",
    "Vitesse de filtration": "Filtration speed",
    "Mode skimmer": "Skimmer mode",
    "Identifiant pompe": "Pump ID",
    "Configuration relais / vitesse": "Relay / speed configuration",
    # VigiBrio
    "Projecteur": "Projector",
    "Vitesse des effets": "Effect speed",
    "Minuterie": "Timer",
    "Ambiance": "Ambience",
    # VigiW@tt
    "Courant": "Current",
    "Tension": "Voltage",
    "Fréquence": "Frequency",
    "Facteur de puissance": "Power factor",
    "N° compteur": "Meter number",
    "Firmware compteur": "Meter firmware",
    # Auxiliary types appended to a name: "Auxiliaire (Chauffage)"
    "Aucun": "None",
    "Chauffage": "Heater",
    "Traitement": "Treatment",
    "Surpresseur": "Booster",
    "Régulation Orp": "ORP regulation",
    "Traitement Orp": "ORP treatment",
}


def is_french(language: str | None) -> bool:
    return (language or "").lower().startswith("fr")


def localize(name: str, language: str | None) -> str:
    """Name shown for a Home Assistant language: French as written in the
    tables, English otherwise (French again when a name has no translation)."""
    if is_french(language):
        return name
    return NAMES_EN.get(name, name)
