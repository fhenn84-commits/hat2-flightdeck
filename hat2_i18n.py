#!/usr/bin/env python3
"""
HAT 2 – traductions (français / anglais).

La langue suit celle du système : français si la session est en français (variables
LANGUAGE, LC_ALL, LC_MESSAGES ou LANG commençant par « fr »), anglais dans tous les
autres cas. Pour forcer une langue (test) :  HAT2_LANG=en  ou  HAT2_LANG=fr.

Les textes du programme sont écrits en français ; ce fichier donne leur version anglaise.
Un texte absent de la table s'affiche simplement en français.
"""
import os

# Numéro de version de l'outil (affiché dans la fenêtre et dans le journal du script).
# À changer à chaque nouvelle version publiée (et ajouter une ligne dans CHANGELOG.md).
APP_VERSION = "0.9.0"
APP_AUTHOR = "iky_tg"          # nom d'auteur public (flightsim.to)


def _detect():
    forced = os.environ.get("HAT2_LANG", "").strip()
    if forced:
        return forced[:2].lower()
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(var, "").strip()
        if value and value not in ("C", "POSIX"):
            return value.split(":")[0][:2].lower()
    return "en"


LANG = "fr" if _detect() == "fr" else "en"


def _(text):
    """Texte traduit dans la langue du système (le texte français sert de clé)."""
    if LANG == "fr":
        return text
    return EN.get(text, text)


EN = {
    # ---------------- hat2_pa.py (script) ----------------
    "Touche inconnue dans '{text}' : {part}": "Unknown key in '{text}': {part}",
    "Fichier de configuration créé : {path}": "Settings file created: {path}",
    "long_press_s doit être entre 0.1 et 3.0": "long_press_s must be between 0.1 and 3.0",
    "layer.byte doit être entre 0 et {max}": "layer.byte must be between 0 and {max}",
    "layer.mask doit être entre 1 et 255": "layer.mask must be between 1 and 255",
    "Raccourcis rechargés.": "Shortcuts reloaded.",
    "hat2_pa.py tourne déjà : cette nouvelle copie s'arrête.":
        "hat2_pa.py is already running: this new copy stops.",
    "Configuration invalide, anciens raccourcis conservés : {exc}":
        "Invalid settings, previous shortcuts kept: {exc}",
    "Plusieurs nodes hidraw correspondent. Lancez d'abord :  python3 hat2_pa.py --probe\n"
    "puis renseignez PHYS_HINT dans le script, ou utilisez --path :\n":
        "Several hidraw nodes match. First run:  python3 hat2_pa.py --probe\n"
        "then set PHYS_HINT in the script, or use --path:\n",
    "(rien)": "(nothing)",
    "[dry] {label} -> ignoré (aucun simulateur lancé)": "[dry] {label} -> ignored (no simulator running)",
    "Lecture de {path}": "Reading {path}",
    "Aucun simulateur lancé : raccourcis suspendus.": "No simulator running: shortcuts paused.",
    "{name} détecté : ses raccourcis sont actifs.": "{name} detected: its shortcuts are active.",
    "ENFONCÉ": "PRESSED",
    "relâché": "released",
    "Aucun node trouvé (vérifiez VENDOR_ID / PRODUCT_ID avec --list).":
        "No node found (check VENDOR_ID / PRODUCT_ID with --list).",
    "Accès refusé à {path} : règle udev incorrecte, ou stick pas rebranché depuis.":
        "Access denied to {path}: wrong udev rule, or stick not replugged since.",
    "Écoute de {n} nodes. Bougez le HAT 2 (Ctrl+C pour arrêter).":
        "Listening to {n} nodes. Move HAT 2 (Ctrl+C to stop).",
    "taille": "size",
    "octet": "byte",
    "Accès refusé à {path}.": "Access denied to {path}.",
    "Ne touchez à RIEN (ni axes ni boutons), puis appuyez sur le bouton à identifier,\n"
    "relâchez-le, et recommencez 2 ou 3 fois. Ctrl+C pour arrêter.":
        "Do NOT touch anything (no axes, no buttons), then press the button to identify,\n"
        "release it, and repeat 2 or 3 times. Ctrl+C to stop.",
    "Impossible de lire {path} : {exc}": "Cannot read {path}: {exc}",
    "Accès refusé à /dev/uinput : règle udev (uaccess) manquante ou session non active.":
        "Access denied to /dev/uinput: missing udev rule (uaccess) or inactive session.",
    "Aucun périphérique trouvé (vérifiez VENDOR_ID / PRODUCT_ID avec --list). "
    "Nouvelle tentative toutes les 2 s...":
        "No device found (check VENDOR_ID / PRODUCT_ID with --list). Retrying every 2 s...",
    "Accès refusé à {path} : règle udev (uaccess) manquante, rebranchez le stick.":
        "Access denied to {path}: missing udev rule (uaccess), replug the stick.",
    "Périphérique perdu ({exc}), nouvelle tentative...": "Device lost ({exc}), retrying...",
    # X-Plane 12 (commandes envoyées en UDP)
    "udp_port doit être entre 1 et 65535": "udp_port must be between 1 and 65535",
    "Commande X-Plane invalide : '{text}' (exemple : sim/autopilot/heading_up)":
        "Invalid X-Plane command: '{text}' (example: sim/autopilot/heading_up)",
    "Commande envoyée à X-Plane ({host}, port {port}) : {cmd}":
        "Command sent to X-Plane ({host}, port {port}): {cmd}",
    "Envoi à X-Plane impossible ({exc}).": "Cannot send to X-Plane ({exc}).",
    "HAT 2 Flightdeck {version} démarré.": "HAT 2 Flightdeck {version} started.",

    # ---------------- hat2_pa_config.py (fenêtre) ----------------
    "Haut": "Up", "Bas": "Down", "Gauche": "Left", "Droite": "Right",
    "Normal": "Normal",
    "B9 maintenu": "B9 held",
    "Fin (End)": "End", "Début (Home)": "Home",
    "Page précédente (Page Up)": "Page Up", "Page suivante (Page Down)": "Page Down",
    "Insert": "Insert", "Suppr (Delete)": "Delete",
    "Flèche haut": "Up arrow", "Flèche bas": "Down arrow",
    "Flèche gauche": "Left arrow", "Flèche droite": "Right arrow",
    "Retour arrière": "Backspace", "Entrée": "Enter", "Espace": "Space",
    "Tabulation": "Tab", "Échap": "Esc", "Pause": "Pause", "Arrêt défil.": "Scroll Lock",
    "Pavé num. {k}": "Keypad {k}",
    "PAVÉ NUM. {k}": "KEYPAD {k}",
    "ENTRÉE": "ENTER",
    "== Installation des composants système ==": "== Installing system components ==",
    "== Terminé ==": "== Done ==",
    "ce fichier ne ressemble pas à une sauvegarde de réglages du HAT 2":
        "this file does not look like a HAT 2 settings backup",
    "— rien —": "— none —",
    "Bibliothèque python3-evdev": "python3-evdev library",
    "Module uinput (clavier virtuel)": "uinput module (virtual keyboard)",
    "Groupe « {group} » créé et utilisateur ajouté": "Group “{group}” created and user added",
    "Groupe actif dans cette session (reconnexion faite)":
        "Group active in this session (logged out and back in)",
    "Règle udev du stick": "Stick udev rule",
    "Lancement automatique à l'ouverture de session": "Start automatically at login",
    "Icône sur le bureau": "Desktop icon",
    "Lancer automatiquement à l'ouverture de session": "Start automatically at login",
    "Entrée dans le menu (catégorie Jeux)": "Menu entry (Games category)",
    "HAT 2 – Raccourcis, script et installation": "HAT 2 – Shortcuts, script and installation",
    "Raccourcis": "Shortcuts",
    "Script": "Script",
    "Installation": "Installation",
    "Prêt. Chaque modification est enregistrée et appliquée immédiatement.":
        "Ready. Every change is saved and applied immediately.",
    "Copier ici les raccourcis de {name}": "Copy the {name} shortcuts here",
    "Remplace les raccourcis de {dst} par ceux de {src} (normal et B9 maintenu)":
        "Replaces the {dst} shortcuts with those of {src} (normal and B9 held)",
    "Activer la couche : tant que B9 est maintenu, le HAT 2 utilise l'onglet « B9 maintenu »":
        "Enable the layer: while B9 is held, HAT 2 uses the “B9 held” tab",
    "Inverser B9 (à cocher seulement si la couche s'active quand B9 est relâché)":
        "Invert B9 (tick only if the layer turns on when B9 is released)",
    "N'envoyer les raccourcis que quand un simulateur (MSFS 2020, MSFS 2024 ou X-Plane 12) est lancé":
        "Send shortcuts only when a simulator (MSFS 2020, MSFS 2024 or X-Plane 12) is running",
    "Seuil clic long (secondes)": "Long press threshold (seconds)",
    "Direction": "Direction",
    "Clic court": "Short press",
    "Clic long (maintenu)": "Long press (held)",
    "Effacer ce raccourci": "Clear this shortcut",
    "Enregistré. Le script applique le changement tout seul.":
        "Saved. The script applies the change by itself.",
    "Copier les raccourcis de {src} dans {dst} ?": "Copy the {src} shortcuts into {dst}?",
    "Les raccourcis actuels de {dst} (normal et B9 maintenu) seront remplacés.":
        "The current {dst} shortcuts (normal and B9 held) will be replaced.",
    "Choisir une touche": "Choose a key",
    "Annuler": "Cancel",
    "Valider": "OK",
    "Modificateurs à maintenir :": "Modifiers to hold:",
    "Ctrl": "Ctrl", "Maj": "Shift", "Alt": "Alt", "Super": "Super",
    "Touche :": "Key:",
    "Appuyez sur la combinaison de touches…": "Press the key combination…",
    "Maintenez Ctrl / Maj / Alt si besoin, puis appuyez sur la touche.\n"
    "Échap : annuler. Une touche manque sur votre clavier ?\n"
    "Utilisez « Choisir dans une liste… ».":
        "Hold Ctrl / Shift / Alt if needed, then press the key.\n"
        "Esc: cancel. A key is missing on your keyboard?\n"
        "Use “Choose from a list…”.",
    "Choisir dans une liste…": "Choose from a list…",
    "Démarrer": "Start",
    "Arrêter": "Stop",
    "Redémarrer": "Restart",
    "Afficher l'icône dans la barre des tâches quand le script tourne":
        "Show the icon in the panel while the script is running",
    "Impossible de modifier le démarrage automatique : {exc}":
        "Cannot change automatic start: {exc}",
    "Pour un Linux neuf (ou après avoir déplacé ce dossier) : le bouton ci-dessous "
    "installe les composants système (mot de passe demandé, une seule fois), "
    "active le lancement automatique, crée l'icône du bureau et l'entrée du menu. "
    "Le stick n'est jamais ouvert pendant l'installation.":
        "For a fresh Linux (or after moving this folder): the button below installs the "
        "system components (password asked, only once), enables automatic start, creates "
        "the desktop icon and the menu entry. The stick is never opened during installation.",
    "Tout installer / réparer (mot de passe demandé)": "Install / repair everything (password asked)",
    "Créer l'icône sur le bureau et l'entrée du menu": "Create the desktop icon and the menu entry",
    "Exporter mes réglages…": "Export my settings…",
    "Importer des réglages…": "Import settings…",
    "Demande du mot de passe administrateur…\n": "Asking for the administrator password…\n",
    "Impossible de lancer pkexec ({exc}).\n"
    "Installez-le avec :  sudo apt install pkexec\n"
    "ou suivez les commandes du fichier REINSTALLATION_HAT2.txt.\n":
        "Cannot start pkexec ({exc}).\n"
        "Install it with:  sudo apt install pkexec\n"
        "or follow the commands in REINSTALLATION_HAT2.txt.\n",
    "\nAuthentification annulée ou refusée : rien n'a été modifié.\n":
        "\nAuthentication cancelled or refused: nothing was changed.\n",
    "\nL'installation a échoué (code {code}). Lisez les messages ci-dessus "
    "(connexion Internet nécessaire pour télécharger python3-evdev).\n":
        "\nInstallation failed (code {code}). Read the messages above "
        "(an Internet connection is needed to download python3-evdev).\n",
    "\nLancement automatique activé.\n": "\nAutomatic start enabled.\n",
    "Icône créée : {path}\n": "Icon created: {path}\n",
    "Entrée du menu créée : {path}\n": "Menu entry created: {path}\n",
    "\nÉtape finale incomplète : {exc}\n": "\nFinal step incomplete: {exc}\n",
    "\nTerminé. IMPORTANT : fermez votre session puis rouvrez-la, et "
    "débranchez/rebranchez le stick, pour que les droits d'accès prennent effet.\n":
        "\nDone. IMPORTANT: log out and back in, and unplug/replug the stick, "
        "so that the access rights take effect.\n",
    "Impossible de créer l'icône : {exc}\n": "Cannot create the icon: {exc}\n",
    "Exporter mes réglages": "Export my settings",
    "Enregistrer": "Save",
    "Réglages exportés vers {path}\n": "Settings exported to {path}\n",
    "Export impossible : {exc}\n": "Export failed: {exc}\n",
    "Importer des réglages": "Import settings",
    "Ouvrir": "Open",
    "Réglages importés depuis {path}\n": "Settings imported from {path}\n",
    "Import impossible : {exc}\n": "Import failed: {exc}\n",
    "Script en marche": "Script running",
    "Script arrêté": "Script stopped",
    "Dernier message : {msg}": "Last message: {msg}",
    "Simulateur lancé : <b>{name}</b> (ses raccourcis sont utilisés)":
        "Simulator running: <b>{name}</b> (its shortcuts are used)",
    "Aucun simulateur lancé (choisissez l'onglet du simulateur à régler)":
        "No simulator running (pick the tab of the simulator to set up)",
    "HAT 2 – script actif (cliquer pour ouvrir)": "HAT 2 – script active (click to open)",

    # ---------------- X-Plane 12 (fenêtre) ----------------
    "Pilote automatique (AP) : marche / arrêt": "Autopilot (AP): on / off",
    "Directeur de vol (FD) : marche / arrêt": "Flight director (FD): on / off",
    "Auto-manette : marche / arrêt": "Autothrottle: on / off",
    "Amortisseur de lacet (YD) : marche / arrêt": "Yaw damper (YD): on / off",
    "Mode cap (HDG)": "Heading mode (HDG)",
    "Cap sélectionné : +": "Selected heading: +",
    "Cap sélectionné : −": "Selected heading: −",
    "Cap sélectionné = cap actuel": "Selected heading = current heading",
    "Mode navigation (NAV)": "Navigation mode (NAV)",
    "Mode approche (APR)": "Approach mode (APR)",
    "Mode back course (BC)": "Back course mode (BC)",
    "Mode altitude (ALT)": "Altitude mode (ALT)",
    "Altitude sélectionnée : +": "Selected altitude: +",
    "Altitude sélectionnée : −": "Selected altitude: −",
    "Mode vitesse verticale (VS)": "Vertical speed mode (VS)",
    "Vitesse verticale : + (monter)": "Vertical speed: + (climb)",
    "Vitesse verticale : − (descendre)": "Vertical speed: − (descend)",
    "Mode changement de niveau (FLC)": "Flight level change mode (FLC)",
    "Vitesse sélectionnée : +": "Selected airspeed: +",
    "Vitesse sélectionnée : −": "Selected airspeed: −",
    "Mode VNAV": "VNAV mode",
    "Pour X-Plane 12, le HAT 2 n'envoie pas de touches : il envoie directement des "
    "commandes X-Plane (en réseau local, sur cet ordinateur). Aucun conflit avec les "
    "raccourcis de X-Plane, et ça marche même si sa fenêtre n'est pas au premier plan. "
    "Dans X-Plane : Settings > Network, « Accept incoming connections » doit être activé.":
        "For X-Plane 12, HAT 2 does not send keys: it sends X-Plane commands directly "
        "(over the local network, on this computer). No conflict with X-Plane shortcuts, and "
        "it works even when the X-Plane window is not in front. "
        "In X-Plane: Settings > Network, “Accept incoming connections” must be enabled.",
    "Port UDP de X-Plane (« Port we receive on », 49000 par défaut)":
        "X-Plane UDP port (“Port we receive on”, 49000 by default)",
    "Choisir une commande X-Plane": "Choose an X-Plane command",
    "Commandes courantes du pilote automatique :": "Common autopilot commands:",
    "Commande X-Plane (modifiable) :": "X-Plane command (editable):",
    "Avion complexe (ex. Zibo 737) : il peut avoir ses propres commandes ; tapez "
    "alors leur nom. Dans X-Plane, Settings > Keyboard montre le nom des commandes.":
        "Complex aircraft (e.g. Zibo 737): it may have its own commands; type their "
        "name then. In X-Plane, Settings > Keyboard shows the command names.",
    "Essayer maintenant dans X-Plane": "Try it now in X-Plane",
    "Nom invalide : une commande ressemble à sim/autopilot/heading_up (sans espace).":
        "Invalid name: a command looks like sim/autopilot/heading_up (no spaces).",
    "Attention : cette commande n'est pas dans la liste officielle de X-Plane "
    "(faute de frappe ? ou commande propre à un avion).":
        "Warning: this command is not in X-Plane's official list "
        "(typo? or a command specific to one aircraft).",
    "Choisissez ou tapez d'abord une commande.": "Choose or type a command first.",
    "Envoyée. Si rien ne bouge dans X-Plane : vérifiez qu'un vol est en cours et "
    "« Accept incoming connections » (Settings > Network).":
        "Sent. If nothing happens in X-Plane: check that a flight is in progress and "
        "“Accept incoming connections” (Settings > Network).",
    "Envoi impossible : {exc}": "Cannot send: {exc}",
    "Enregistré, mais attention : {combo} est aussi envoyé par un bouton de l'écran de la "
    "manette des gaz (selon sa programmation).":
        "Saved, but beware: {combo} is also sent by a throttle screen button "
        "(depending on its programming).",
    "Ouvrir HAT 2…": "Open HAT 2…",
    "Arrêter le script": "Stop the script",
    "Quitter (icône et fenêtre)": "Quit (icon and window)",

    # ---------------- version, désinstallation ----------------
    "== Désinstallation des composants système ==": "== Removing system components ==",
    "Tout désinstaller… (mot de passe demandé)": "Uninstall everything… (password asked)",
    "Désinstaller HAT 2 de cet ordinateur ?": "Uninstall HAT 2 from this computer?",
    "Effacer aussi mes réglages (raccourcis) et le journal":
        "Also delete my settings (shortcuts) and the log",
    "Script arrêté.\n": "Script stopped.\n",
    "Seront retirés : le lancement automatique, l'icône du bureau, l'entrée du menu, "
    "la règle udev du stick et le groupe « {group} ». Le script sera arrêté.\n\n"
    "Seront gardés : le dossier de HAT 2 (à effacer vous-même ensuite si vous voulez), "
    "le module uinput et les paquets Python (d'autres programmes peuvent s'en servir), "
    "et les autres règles udev.":
        "Will be removed: automatic start, desktop icon, menu entry, the stick udev rule "
        "and the “{group}” group. The script will be stopped.\n\n"
        "Will be kept: the HAT 2 folder (delete it yourself afterwards if you wish), "
        "the uinput module and the Python packages (other programs may use them), "
        "and the other udev rules.",
    "\nDésinstallation terminée. Fermez votre session puis rouvrez-la pour qu'elle "
    "soit complète. Vous pouvez ensuite effacer le dossier {folder}.\n"
    "Pour réinstaller : relancez hat2_pa_config.py, onglet Installation.\n":
        "\nUninstall finished. Log out and back in to complete it. You can then delete "
        "the folder {folder}.\n"
        "To reinstall: run hat2_pa_config.py again, Installation tab.\n",
    "Retiré : {path}\n": "Removed: {path}\n",
    "HAT 2 Flightdeck, version {version} – par {author} – licence MIT":
        "HAT 2 Flightdeck, version {version} – by {author} – MIT license",
    "\nLa désinstallation a échoué (code {code}). Lisez les messages ci-dessus.\n":
        "\nUninstall failed (code {code}). Read the messages above.\n",
}
