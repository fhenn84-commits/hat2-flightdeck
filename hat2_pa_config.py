#!/usr/bin/env python3
"""
HAT 2 – utilitaire unique (GTK3, Cinnamon / GNOME).

Trois onglets :
  - Raccourcis   : un onglet par simulateur (MSFS 2020, MSFS 2024, X-Plane 12), chacun avec ses
                   actions (normal et « B9 maintenu ») ; le simulateur lancé est détecté tout seul.
                   MSFS : des touches clavier ; X-Plane 12 : des commandes X-Plane (envoyées en UDP)
  - Script       : démarrer / arrêter / redémarrer hat2_pa.py, lancement automatique
  - Installation : (ré)installation sur un Linux neuf, sauvegarde des réglages

Une icône apparaît dans la zone de notification de la barre des tâches tant que le script
tourne : un clic ouvre cette fenêtre, un clic droit propose d'arrêter le script.
(Le programme reste alors actif en arrière-plan ; lancé avec --tray, il démarre sans fenêtre.)

Les fichiers hat2_pa.py et hat2_pa_config.py doivent rester dans le même dossier.
Ce programme ne touche JAMAIS au stick lui-même.
"""
import getpass
import grp
import json
import os
import shutil
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")

# Nom du programme vu par le gestionnaire de fenêtres (WM_CLASS). Il DOIT être réglé avant
# le chargement de Gtk : c'est grâce à lui que Cinnamon relie la fenêtre à l'entrée du menu
# (StartupWMClass) et affiche la bonne icône dans la liste groupée des fenêtres.
APP_ID = "fr.hat2.pa.config"
from gi.repository import GLib  # noqa: E402
GLib.set_prgname(APP_ID)
GLib.set_application_name("HAT 2 Flightdeck")
from gi.repository import Gdk  # noqa: E402
Gdk.set_program_class(APP_ID)
from gi.repository import Gio, Gtk, Pango  # noqa: E402

from hat2_i18n import APP_AUTHOR, APP_VERSION, LANG, _   # noqa: E402  (français ou anglais selon la langue du système)

try:                                        # sans python3-evdev, la fenêtre s'ouvre quand même
    from evdev import ecodes                # (pour pouvoir l'installer depuis l'onglet Installation)
except ImportError:
    ecodes = None

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "hat2_pa.py")
CONFIG_GUI = os.path.abspath(__file__)
CONFIG_PATH = os.path.expanduser("~/.config/hat2-pa/mapping.json")
LOG = os.path.expanduser("~/.cache/hat2-pa.log")
AUTOSTART = os.path.expanduser("~/.config/autostart/hat2-pa.desktop")
TRAY_AUTOSTART = os.path.expanduser("~/.config/autostart/hat2-pa-tray.desktop")
TRAY_ICON_NAME = "input-gaming"
DESKTOP_FILE_NAME = "hat2-config.desktop"
# Entrée du menu Mint : porte le même nom que APP_ID pour que Cinnamon l'associe à la fenêtre.
MENU_FILE = os.path.expanduser(f"~/.local/share/applications/{APP_ID}.desktop")
OLD_DESKTOP_FILE_NAME = "hat2-controle.desktop"       # ancienne icône (utilitaire fusionné)

USB_VENDOR = "10f5"                                    # Turtle Beach
USB_PRODUCT = "7084"                                   # le STICK (le throttle est 7085)
GROUP = "flightstick"
UDEV_RULE_PATH = "/etc/udev/rules.d/70-flightdeck-hat2.rules"
MODULES_LOAD_PATH = "/etc/modules-load.d/uinput.conf"

DIRECTIONS = [(1, _("Haut")), (5, _("Bas")), (7, _("Gauche")), (3, _("Droite"))]
MAPPINGS = [("mapping", _("Normal")), ("mapping_layer", _("B9 maintenu"))]
# Simulateurs : (clé dans mapping.json, nom affiché, programme du jeu).
# Doit rester identique à PROFILES dans hat2_pa.py.
PROFILES = [("msfs2020", "MSFS 2020", "FlightSimulator.exe"),
            ("msfs2024", "MSFS 2024", "FlightSimulator2024.exe"),
            ("xplane12", "X-Plane 12", "X-Plane-x86_64")]
# Profils qui envoient des commandes X-Plane (UDP local) au lieu de touches clavier.
XPLANE_PROFILES = {"xplane12"}
XPLANE_HOST = "127.0.0.1"
XPLANE_PORT = 49000
XP_CMD_RE = re.compile(r"^[A-Za-z0-9_.\-]+(/[A-Za-z0-9_.\-]+)+$")   # même règle que hat2_pa.py
# Commandes X-Plane courantes du pilote automatique (avions X-Plane « standard »). Les avions
# complexes (ex. Zibo 737) ont parfois leurs propres commandes : on peut les taper à la main.
XP_COMMANDS = [
    ("sim/autopilot/servos_toggle", _("Pilote automatique (AP) : marche / arrêt")),
    ("sim/autopilot/fdir_toggle", _("Directeur de vol (FD) : marche / arrêt")),
    ("sim/autopilot/autothrottle_toggle", _("Auto-manette : marche / arrêt")),
    ("sim/systems/yaw_damper_toggle", _("Amortisseur de lacet (YD) : marche / arrêt")),
    ("sim/autopilot/heading", _("Mode cap (HDG)")),
    ("sim/autopilot/heading_up", _("Cap sélectionné : +")),
    ("sim/autopilot/heading_down", _("Cap sélectionné : −")),
    ("sim/autopilot/heading_sync", _("Cap sélectionné = cap actuel")),
    ("sim/autopilot/NAV", _("Mode navigation (NAV)")),
    ("sim/autopilot/approach", _("Mode approche (APR)")),
    ("sim/autopilot/back_course", _("Mode back course (BC)")),
    ("sim/autopilot/altitude_hold", _("Mode altitude (ALT)")),
    ("sim/autopilot/altitude_up", _("Altitude sélectionnée : +")),
    ("sim/autopilot/altitude_down", _("Altitude sélectionnée : −")),
    ("sim/autopilot/vertical_speed", _("Mode vitesse verticale (VS)")),
    ("sim/autopilot/nose_up", _("Vitesse verticale : + (monter)")),
    ("sim/autopilot/nose_down", _("Vitesse verticale : − (descendre)")),
    ("sim/autopilot/level_change", _("Mode changement de niveau (FLC)")),
    ("sim/autopilot/airspeed_up", _("Vitesse sélectionnée : +")),
    ("sim/autopilot/airspeed_down", _("Vitesse sélectionnée : −")),
    ("sim/autopilot/vnav", _("Mode VNAV")),
]
XP_LABELS = dict(XP_COMMANDS)
# Liste officielle des commandes livrée avec X-Plane (sert seulement à prévenir d'une faute de frappe)
XP_COMMANDS_FILES = [os.path.expanduser(p) for p in (
    "~/.steam/steam/steamapps/common/X-Plane 12/Resources/plugins/Commands.txt",
    "~/.local/share/Steam/steamapps/common/X-Plane 12/Resources/plugins/Commands.txt")]
# Raccourcis actuellement programmés sur les boutons de l'écran de la manette des gaz (event24,
# programmation MSFS 2020, modifiable avec l'utilitaire Turtle Beach) : simple avertissement.
RESERVED_COMBOS = ({"ctrl", "shift", "k"}, {"ctrl", "shift", "l"})

# codes evdev des touches modificatrices (Ctrl, Maj, Alt, Alt Gr, Super : gauche/droite)
MODIFIER_CODES = {29, 97, 42, 54, 56, 100, 125, 126}
MODIFIERS = [("ctrl", Gdk.ModifierType.CONTROL_MASK),
             ("shift", Gdk.ModifierType.SHIFT_MASK),
             ("alt", Gdk.ModifierType.MOD1_MASK),
             ("super", Gdk.ModifierType.SUPER_MASK)]

# Touches proposées dans « Choisir dans une liste… » (utile quand le clavier ne les a pas
# ou les partage avec le pavé numérique, comme sur beaucoup de portables).
KEY_CHOICES = (
    [("end", _("Fin (End)")), ("home", _("Début (Home)")),
     ("pageup", _("Page précédente (Page Up)")), ("pagedown", _("Page suivante (Page Down)")),
     ("insert", _("Insert")), ("delete", _("Suppr (Delete)")),
     ("up", _("Flèche haut")), ("down", _("Flèche bas")),
     ("left", _("Flèche gauche")), ("right", _("Flèche droite")),
     ("backspace", _("Retour arrière")), ("enter", _("Entrée")), ("space", _("Espace")),
     ("tab", _("Tabulation")), ("esc", _("Échap")), ("pause", _("Pause")),
     ("scrolllock", _("Arrêt défil."))]
    + [(f"f{i}", f"F{i}") for i in range(1, 25)]
    + [(f"kp{i}", _("Pavé num. {k}").format(k=i)) for i in range(10)]
    + [(key, _("Pavé num. {k}").format(k=sign))
       for key, sign in (("kpplus", "+"), ("kpminus", "-"), ("kpasterisk", "*"),
                         ("kpslash", "/"), ("kpenter", _("Entrée")), ("kpdot", "."))]
)
KP_LABELS = {"kpplus": "+", "kpminus": "-", "kpasterisk": "*",
             "kpslash": "/", "kpenter": _("ENTRÉE"), "kpdot": "."}

# Étape « système » de l'installation : exécutée UNE SEULE FOIS, avec mot de passe
# (pkexec), jamais au démarrage de l'ordinateur. Aucune ouverture du stick.
ROOT_SCRIPT = f"""set -e
export DEBIAN_FRONTEND=noninteractive
USER_NAME="$1"
echo "{_("== Installation des composants système ==")}"
apt-get install -y python3-evdev python3-gi gir1.2-gtk-3.0
modprobe uinput
echo uinput > {MODULES_LOAD_PATH}
groupadd -f {GROUP}
usermod -aG {GROUP} "$USER_NAME"
cat > {UDEV_RULE_PATH} <<'EOF'
KERNEL=="uinput", SUBSYSTEM=="misc", OPTIONS+="static_node=uinput", TAG+="uaccess"
SUBSYSTEM=="hidraw", ATTRS{{idVendor}}=="{USB_VENDOR}", ATTRS{{idProduct}}=="{USB_PRODUCT}", GROUP="{GROUP}", MODE="0660"
EOF
udevadm control --reload
udevadm trigger --subsystem-match=misc --action=change
echo "{_("== Terminé ==")}"
"""

# Désinstallation, partie « système » (mot de passe demandé une fois). On retire seulement ce que
# l'installation de HAT 2 a créé. On GARDE : le module uinput (/etc/modules-load.d/uinput.conf,
# d'autres programmes comme Steam peuvent s'en servir), les paquets python3-evdev / GTK, et les
# règles udev qui ne sont pas à HAT 2 (ex. 71-flightdeck-stick-souris.rules).
ROOT_UNINSTALL_SCRIPT = f"""set -e
USER_NAME="$1"
echo "{_("== Désinstallation des composants système ==")}"
rm -f {UDEV_RULE_PATH}
if getent group {GROUP} >/dev/null; then
  gpasswd -d "$USER_NAME" {GROUP} 2>/dev/null || true
  groupdel {GROUP} || true
fi
udevadm control --reload
udevadm trigger --subsystem-match=hidraw --action=change
echo "{_("== Terminé ==")}"
"""


# --------------------------------------------------------------------------
# Réglages (mapping.json)
# --------------------------------------------------------------------------
def empty_mapping():
    return {str(d): {"short": "", "long": ""} for d, _name in DIRECTIONS}


def default_data():
    return {"long_press_s": 0.4,
            "layer": {"enabled": False, "byte": 21, "mask": 1, "pressed_when_set": True},
            "game_filter": {"enabled": True},
            "tray_icon": {"enabled": True},
            "profiles": {key: dict({"process": proc, "mapping": empty_mapping(),
                                    "mapping_layer": empty_mapping()},
                                   **({"udp_port": XPLANE_PORT} if key in XPLANE_PROFILES else {}))
                         for key, _label, proc in PROFILES}}


def saved_profile(saved, key):
    """Réglages enregistrés d'un simulateur. Un ancien fichier (avant MSFS 2024) avait ses
    raccourcis à la racine : ils deviennent automatiquement ceux de MSFS 2020."""
    profiles = saved.get("profiles")
    if isinstance(profiles, dict):
        return profiles.get(key) or {}
    if key == PROFILES[0][0]:
        old = {"mapping": saved.get("mapping"), "mapping_layer": saved.get("mapping_layer")}
        proc = (saved.get("game_filter") or {}).get("process")
        if proc:
            old["process"] = proc
        return old
    return {}


def load():
    data = default_data()
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            saved = json.load(f)
        data["long_press_s"] = float(saved.get("long_press_s", 0.4))
        for key, value in (saved.get("layer") or {}).items():
            if key in data["layer"]:
                data["layer"][key] = value
        if "enabled" in (saved.get("game_filter") or {}):
            data["game_filter"]["enabled"] = bool(saved["game_filter"]["enabled"])
        for key, value in (saved.get("tray_icon") or {}).items():
            if key in data["tray_icon"]:
                data["tray_icon"][key] = value
        for pkey, _label, proc in PROFILES:
            sp = saved_profile(saved, pkey)
            target = data["profiles"][pkey]
            target["process"] = str(sp.get("process") or proc)
            if pkey in XPLANE_PROFILES:
                try:
                    port = int(sp.get("udp_port") or XPLANE_PORT)
                    target["udp_port"] = port if 1 <= port <= 65535 else XPLANE_PORT
                except (TypeError, ValueError):
                    pass
            for mkey, _title in MAPPINGS:
                for d, _n in DIRECTIONS:
                    entry = (sp.get(mkey) or {}).get(str(d), {})
                    target[mkey][str(d)] = {"short": entry.get("short", ""),
                                            "long": entry.get("long", "")}
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return data


def check_settings_file(path):
    """Vérifie qu'un fichier de réglages à importer est un JSON plausible."""
    with open(path, encoding="utf-8") as f:
        saved = json.load(f)
    if not isinstance(saved, dict) or not (isinstance(saved.get("profiles"), dict)
                                           or isinstance(saved.get("mapping"), dict)):
        raise ValueError(_("ce fichier ne ressemble pas à une sauvegarde de réglages du HAT 2"))
    return saved


def key_label(part):
    """Nom de la touche tel qu'il est imprimé sur VOTRE clavier (disposition active).
    Ne change rien à ce qui est envoyé : sert uniquement à l'affichage."""
    if part.startswith("kp"):                  # pavé numérique : nom explicite (évite « KP_End »)
        if part[2:].isdigit():
            return _("PAVÉ NUM. {k}").format(k=part[2:])
        if part in KP_LABELS:
            return _("PAVÉ NUM. {k}").format(k=KP_LABELS[part])
    try:
        code = ecodes.ecodes["KEY_" + part.upper()]
        keymap = Gdk.Keymap.get_for_display(Gdk.Display.get_default())
        ok, keys, keyvals = keymap.get_entries_for_keycode(code + 8)
        if ok:
            for key, keyval in zip(keys, keyvals):
                if key.group == 0 and key.level == 0:
                    char = Gdk.keyval_to_unicode(keyval)
                    if char and chr(char).isprintable() and chr(char) != " ":
                        return chr(char).upper()
                    return (Gdk.keyval_name(keyval) or part).upper()
    except Exception:
        pass
    return part.upper()          # repli : nom de position (ex. « Q » pour la touche A)


def pretty(text):
    if not text:
        return _("— rien —")
    parts = text.split("+")
    return " + ".join(p.upper() if p in ("ctrl", "shift", "alt", "super") else key_label(p)
                      for p in parts)


def pretty_action(pkey, text):
    """Texte affiché sur un bouton : touches (MSFS) ou nom de la commande (X-Plane)."""
    if pkey not in XPLANE_PROFILES:
        return pretty(text)
    if not text:
        return _("— rien —")
    return XP_LABELS.get(text, text)


_XP_KNOWN = None


def xplane_known_commands():
    """Commandes listées dans Commands.txt de X-Plane (ensemble vide si fichier introuvable)."""
    global _XP_KNOWN
    if _XP_KNOWN is None:
        _XP_KNOWN = set()
        for path in XP_COMMANDS_FILES:
            try:
                with open(path, encoding="utf-8", errors="ignore") as f:
                    _XP_KNOWN = {line.split()[0] for line in f if line.strip()}
                break
            except OSError:
                continue
    return _XP_KNOWN


def send_xplane(port, command):
    """Envoie UNE commande à X-Plane (UDP local, message « CMND »), comme hat2_pa.py."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.sendto(b"CMND\0" + command.encode("ascii") + b"\0", (XPLANE_HOST, port))


def detect_game(profiles):
    """Clé du simulateur lancé (ex. "msfs2024") ou None. Même règle que dans hat2_pa.py :
    nom EXACT du programme (sans le dossier, casse ignorée) dans /proc/*/cmdline."""
    wanted = {str(p.get("process", "")).lower(): key for key, p in profiles.items()
              if p.get("process")}
    found = set()
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/cmdline", "rb") as f:
                args = f.read().lower().split(b"\0")
        except OSError:
            continue
        for arg in args:
            base = arg.decode("utf-8", "ignore").replace("\\", "/").rsplit("/", 1)[-1]
            if base in wanted:
                found.add(wanted[base])
    for key, _label, _proc in PROFILES:
        if key in found:
            return key
    return None


# --------------------------------------------------------------------------
# Contrôle du script (démarrer / arrêter / redémarrer)
# --------------------------------------------------------------------------
def script_pids():
    """PID des processus qui exécutent hat2_pa.py (ou qui vont le lancer dans quelques secondes
    via l'entrée de démarrage automatique)."""
    me = os.getpid()
    pids = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit() or int(entry) == me:
            continue
        try:
            with open(f"/proc/{entry}/cmdline", "rb") as f:
                raw = f.read()
        except OSError:
            continue
        args = [a.decode("utf-8", "ignore") for a in raw.split(b"\0") if a]
        if not args:
            continue
        prog = os.path.basename(args[0])
        if prog.startswith("python"):
            if any(os.path.basename(a) == "hat2_pa.py" for a in args[1:]):
                pids.append(int(entry))
        elif prog in ("sh", "bash", "dash"):
            # démarrage différé en attente : exactement la forme écrite par set_autostart()
            if any(a.strip().startswith("sleep ") and "&& exec python" in a and "hat2_pa.py" in a
                   for a in args[1:]):
                pids.append(int(entry))
    return pids


def start():
    """Lance le script s'il ne tourne pas déjà. Retourne le processus lancé, ou None."""
    if script_pids():
        return None
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "ab") as log:
        return subprocess.Popen([sys.executable, SCRIPT], stdin=subprocess.DEVNULL,
                                stdout=log, stderr=log, start_new_session=True, close_fds=True)


def stop(timeout=3.0):
    """Arrête proprement le script (SIGTERM), puis de force s'il ne répond pas."""
    for pid in script_pids():
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if not script_pids():
            return
        time.sleep(0.1)
    for pid in script_pids():
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    # on attend que l'ancienne copie ait vraiment disparu : sinon « Redémarrer » lancerait la
    # nouvelle copie trop tôt, et le verrou de hat2_pa.py la refuserait
    end = time.monotonic() + 2.0
    while script_pids() and time.monotonic() < end:
        time.sleep(0.1)


def autostart_content():
    return ("[Desktop Entry]\n"
            "Type=Application\n"
            "Name=HAT2 Flightdeck\n"
            f"Exec=sh -c 'sleep 8 && exec python3 \"{SCRIPT}\" >> \"$HOME/.cache/hat2-pa.log\" 2>&1'\n"
            "X-GNOME-Autostart-enabled=true\n")


def tray_autostart_content():
    return ("[Desktop Entry]\n"
            "Type=Application\n"
            "Name=HAT2 Flightdeck (tray icon)\n"
            f"Exec=sh -c 'sleep 10 && exec python3 \"{CONFIG_GUI}\" --tray'\n"
            "X-GNOME-Autostart-enabled=true\n")


def autostart_up_to_date():
    """False si les entrées de démarrage automatique pointent vers un ancien emplacement."""
    for path, content in ((AUTOSTART, autostart_content), (TRAY_AUTOSTART, tray_autostart_content)):
        try:
            with open(path, encoding="utf-8") as f:
                if f.read() != content():
                    return False
        except OSError:
            return False
    return True


def autostart_enabled():
    try:
        with open(AUTOSTART, encoding="utf-8") as f:
            text = f.read().lower().replace(" ", "")
    except OSError:
        return False
    return "hidden=true" not in text and "x-gnome-autostart-enabled=false" not in text


def set_autostart(on):
    """Active ou désactive le démarrage à l'ouverture de session : le script ET son icône."""
    for path, content in ((AUTOSTART, autostart_content), (TRAY_AUTOSTART, tray_autostart_content)):
        if on:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(content())
            os.replace(tmp, path)
        else:
            try:
                os.remove(path)
            except FileNotFoundError:
                pass


def last_log_line():
    try:
        with open(LOG, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 2000))
            lines = f.read().decode("utf-8", "ignore").strip().splitlines()
        return lines[-1] if lines else ""
    except OSError:
        return ""


# --------------------------------------------------------------------------
# Installation (icône du bureau, vérifications)
# --------------------------------------------------------------------------
_DESKTOP_DIR = None


def desktop_dir():
    global _DESKTOP_DIR
    if _DESKTOP_DIR:
        return _DESKTOP_DIR
    try:
        out = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True,
                             timeout=5).stdout.strip()
        if out:
            _DESKTOP_DIR = out
            return out
    except (OSError, subprocess.SubprocessError):
        pass
    return os.path.expanduser("~/Desktop")


def desktop_launcher_content():
    return ("[Desktop Entry]\n"
            "Type=Application\n"
            "Name=HAT 2 Shortcuts\n"
            "Name[fr]=Raccourcis HAT 2\n"
            "Comment=HAT 2 shortcuts, script control and installation\n"
            "Comment[fr]=Raccourcis, contrôle du script et installation du HAT 2\n"
            f"Exec=python3 \"{CONFIG_GUI}\"\n"
            f"Icon={TRAY_ICON_NAME}\n"
            f"StartupWMClass={APP_ID}\n"
            "Terminal=false\n")


def menu_entry_content():
    """Entrée du menu Mint (catégorie Jeux). StartupWMClass relie la fenêtre à cette entrée :
    c'est ce qui donne la bonne icône dans la liste groupée des fenêtres."""
    return ("[Desktop Entry]\n"
            "Type=Application\n"
            "Name=HAT 2 Flightdeck\n"
            "GenericName=HAT 2 shortcuts\n"
            "GenericName[fr]=Raccourcis du HAT 2\n"
            "Comment=HAT 2 shortcuts (MSFS 2020 / 2024, X-Plane 12), script control and installation\n"
            "Comment[fr]=Raccourcis du HAT 2 (MSFS 2020 / 2024, X-Plane 12), contrôle du script et installation\n"
            f"Exec=python3 \"{CONFIG_GUI}\"\n"
            f"Icon={TRAY_ICON_NAME}\n"
            f"StartupWMClass={APP_ID}\n"
            "Terminal=false\n"
            "Categories=Game;Simulation;\n"
            "Keywords=HAT;joystick;Flightdeck;MSFS;X-Plane;Turtle Beach;\n")


def menu_entry_up_to_date():
    try:
        with open(MENU_FILE, encoding="utf-8") as f:
            return f.read() == menu_entry_content()
    except OSError:
        return False


def create_menu_entry():
    """Crée (ou répare) l'entrée du menu. Aucun mot de passe : fichier de l'utilisateur."""
    os.makedirs(os.path.dirname(MENU_FILE), exist_ok=True)
    tmp = MENU_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(menu_entry_content())
    os.chmod(tmp, 0o755)
    os.replace(tmp, MENU_FILE)
    try:                     # demande au menu de se rafraîchir (facultatif)
        subprocess.run(["update-desktop-database", os.path.dirname(MENU_FILE)],
                       capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass
    return MENU_FILE


def desktop_launcher_up_to_date():
    """False si l'icône du bureau existe mais pointe vers un ancien emplacement."""
    path = os.path.join(desktop_dir(), DESKTOP_FILE_NAME)
    try:
        with open(path, encoding="utf-8") as f:
            return f.read() == desktop_launcher_content()
    except OSError:
        return True                                    # pas d'icône : rien à réparer


def create_desktop_launcher():
    """Crée l'icône du bureau (et retire l'ancienne icône « Contrôle HAT 2 » devenue inutile)."""
    folder = desktop_dir()
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, DESKTOP_FILE_NAME)
    with open(path, "w", encoding="utf-8") as f:
        f.write(desktop_launcher_content())
    os.chmod(path, 0o755)
    try:
        os.remove(os.path.join(folder, OLD_DESKTOP_FILE_NAME))
    except FileNotFoundError:
        pass
    return path


def remove_user_files(remove_settings):
    """Partie « utilisateur » de la désinstallation : démarrage automatique, icône du bureau,
    entrée du menu (et, si demandé, les réglages et le journal). Retourne les fichiers retirés."""
    paths = [AUTOSTART, TRAY_AUTOSTART, MENU_FILE,
             os.path.join(desktop_dir(), DESKTOP_FILE_NAME),
             os.path.join(desktop_dir(), OLD_DESKTOP_FILE_NAME)]
    if remove_settings:
        paths += [CONFIG_PATH, LOG, LOG + ".1"]
    removed = []
    for path in paths:
        try:
            os.remove(path)
            removed.append(path)
        except FileNotFoundError:
            pass
    if remove_settings:
        try:
            os.rmdir(os.path.dirname(CONFIG_PATH))       # seulement s'il est vide
        except OSError:
            pass
    return removed


def install_checks():
    """Liste de (libellé, ok) décrivant l'état de l'installation."""
    user = getpass.getuser()
    try:
        g = grp.getgrnam(GROUP)
        in_group = user in g.gr_mem
        active = g.gr_gid in os.getgroups()
    except KeyError:
        in_group = active = False
    return [
        (_("Bibliothèque python3-evdev"), ecodes is not None),
        (_("Module uinput (clavier virtuel)"), os.path.exists("/dev/uinput")),
        (_("Groupe « {group} » créé et utilisateur ajouté").format(group=GROUP), in_group),
        (_("Groupe actif dans cette session (reconnexion faite)"), active),
        (_("Règle udev du stick"), os.path.exists(UDEV_RULE_PATH)),
        (_("Lancement automatique à l'ouverture de session"), autostart_enabled()),
        (_("Icône sur le bureau"), os.path.exists(os.path.join(desktop_dir(), DESKTOP_FILE_NAME))),
        (_("Entrée dans le menu (catégorie Jeux)"), os.path.exists(MENU_FILE)),
    ]


# --------------------------------------------------------------------------
# Interface
# --------------------------------------------------------------------------
class App(Gtk.Window):
    def __init__(self, on_tray_changed=None):
        super().__init__(title=_("HAT 2 – Raccourcis, script et installation")
                         + f"  (v{APP_VERSION})")
        self.set_icon_name(TRAY_ICON_NAME)
        self.on_tray_changed = on_tray_changed or (lambda enabled: None)
        self.set_border_width(12)
        self.set_resizable(False)
        self.data = load()
        self.buttons = {}
        self.port_spins = {}
        self.children = []            # processus lancés par cette fenêtre (pour éviter les zombies)
        self.install_proc = None
        self.uninstalling = False     # True pendant la désinstallation (même sortie que l'installation)
        self.remove_settings = False
        self.detected = "?"           # simulateur détecté au dernier rafraîchissement

        top = Gtk.Notebook()
        self.add(top)
        top.append_page(self.build_keys_page(), Gtk.Label(label=_("Raccourcis")))
        top.append_page(self.build_script_page(), Gtk.Label(label=_("Script")))
        top.append_page(self.build_install_page(), Gtk.Label(label=_("Installation")))

        self.refresh()
        self.set_status(_("Prêt. Chaque modification est enregistrée et appliquée immédiatement."))
        self.tick()

    # ======================= onglet Raccourcis ===========================
    def build_keys_page(self):
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        vbox.set_border_width(10)

        self.detected_label = Gtk.Label(xalign=0)
        vbox.pack_start(self.detected_label, False, False, 0)

        # un onglet par simulateur, chacun avec ses deux tableaux (normal / B9 maintenu)
        self.sim_tabs = Gtk.Notebook()
        for pkey, plabel, _proc in PROFILES:
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            page.set_border_width(6)
            if pkey in XPLANE_PROFILES:
                page.pack_start(self.build_xplane_header(pkey), False, False, 0)
            inner = Gtk.Notebook()
            for mkey, title in MAPPINGS:
                inner.append_page(self.build_table(pkey, mkey), Gtk.Label(label=title))
            page.pack_start(inner, True, True, 0)
            for okey, olabel, _p in PROFILES:
                # copie seulement entre simulateurs du même genre (touches MSFS <-> touches MSFS)
                if okey != pkey and (okey in XPLANE_PROFILES) == (pkey in XPLANE_PROFILES):
                    copy = Gtk.Button(label=_("Copier ici les raccourcis de {name}").format(
                        name=olabel))
                    copy.set_tooltip_text(_("Remplace les raccourcis de {dst} par ceux de {src} "
                                            "(normal et B9 maintenu)").format(dst=plabel, src=olabel))
                    copy.connect("clicked", self.on_copy_profile, okey, pkey)
                    page.pack_start(copy, False, False, 0)
            self.sim_tabs.append_page(page, Gtk.Label(label=plabel))
        vbox.pack_start(self.sim_tabs, True, True, 0)

        self.layer_check = Gtk.CheckButton(
            label=_("Activer la couche : tant que B9 est maintenu, le HAT 2 utilise l'onglet « B9 maintenu »"))
        self.layer_check.set_active(bool(self.data["layer"]["enabled"]))
        self.layer_check.connect("toggled", self.on_layer_toggled)
        vbox.pack_start(self.layer_check, False, False, 0)

        self.invert_check = Gtk.CheckButton(
            label=_("Inverser B9 (à cocher seulement si la couche s'active quand B9 est relâché)"))
        self.invert_check.set_active(not self.data["layer"]["pressed_when_set"])
        self.invert_check.connect("toggled", self.on_invert_toggled)
        vbox.pack_start(self.invert_check, False, False, 0)

        self.game_check = Gtk.CheckButton(
            label=_("N'envoyer les raccourcis que quand un simulateur (MSFS 2020, MSFS 2024 ou X-Plane 12) est lancé"))
        self.game_check.set_active(bool(self.data["game_filter"]["enabled"]))
        self.game_check.connect("toggled", self.on_game_toggled)
        vbox.pack_start(self.game_check, False, False, 0)

        row = Gtk.Box(spacing=10)
        row.pack_start(Gtk.Label(label=_("Seuil clic long (secondes)"), xalign=0), False, False, 0)
        adj = Gtk.Adjustment(value=self.data["long_press_s"], lower=0.2, upper=1.5,
                             step_increment=0.05, page_increment=0.1)
        self.spin = Gtk.SpinButton(adjustment=adj, digits=2)
        self.spin.connect("value-changed", self.on_threshold)
        row.pack_start(self.spin, False, False, 0)
        vbox.pack_start(row, False, False, 0)

        self.status = Gtk.Label(xalign=0)
        vbox.pack_start(self.status, False, False, 0)
        return vbox

    def build_xplane_header(self, pkey):
        """Explications et port UDP en haut de l'onglet X-Plane."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        info = Gtk.Label(xalign=0)
        info.set_line_wrap(True)
        info.set_max_width_chars(70)
        info.set_text(_("Pour X-Plane 12, le HAT 2 n'envoie pas de touches : il envoie directement des "
                        "commandes X-Plane (en réseau local, sur cet ordinateur). Aucun conflit avec les "
                        "raccourcis de X-Plane, et ça marche même si sa fenêtre n'est pas au premier plan. "
                        "Dans X-Plane : Settings > Network, « Accept incoming connections » doit être activé."))
        box.pack_start(info, False, False, 0)
        row = Gtk.Box(spacing=10)
        row.pack_start(Gtk.Label(label=_("Port UDP de X-Plane (« Port we receive on », 49000 par défaut)"),
                                 xalign=0), False, False, 0)
        adj = Gtk.Adjustment(value=self.data["profiles"][pkey].get("udp_port", XPLANE_PORT),
                             lower=1024, upper=65535, step_increment=1, page_increment=10)
        spin = Gtk.SpinButton(adjustment=adj, digits=0)
        spin.connect("value-changed", self.on_port_changed, pkey)
        row.pack_start(spin, False, False, 0)
        box.pack_start(row, False, False, 0)
        self.port_spins[pkey] = spin
        return box

    def on_port_changed(self, spin, pkey):
        self.data["profiles"][pkey]["udp_port"] = int(spin.get_value())
        self.save()

    def build_table(self, pkey, mkey):
        grid = Gtk.Grid(column_spacing=12, row_spacing=10)
        grid.set_border_width(10)
        for col, title in enumerate((_("Direction"), _("Clic court"), _("Clic long (maintenu)"))):
            lab = Gtk.Label()
            lab.set_markup(f"<b>{title}</b>")
            grid.attach(lab, col, 0, 1, 1)
        for row, (d, name) in enumerate(DIRECTIONS, start=1):
            grid.attach(Gtk.Label(label=name, xalign=0), 0, row, 1, 1)
            for col, kind in ((1, "short"), (2, "long")):
                box = Gtk.Box(spacing=4)
                btn = Gtk.Button(label=" ")
                btn.set_size_request(190, -1)
                btn.get_child().set_ellipsize(Pango.EllipsizeMode.END)   # noms de commandes longs
                btn.get_child().set_max_width_chars(30)
                btn.connect("clicked", self.on_capture, pkey, mkey, d, kind)
                clear = Gtk.Button.new_from_icon_name("edit-clear-symbolic", Gtk.IconSize.BUTTON)
                clear.set_tooltip_text(_("Effacer ce raccourci"))
                clear.connect("clicked", self.on_clear, pkey, mkey, d, kind)
                box.pack_start(btn, True, True, 0)
                box.pack_start(clear, False, False, 0)
                grid.attach(box, col, row, 1, 1)
                self.buttons[(pkey, mkey, d, kind)] = btn
        return grid

    def refresh(self):
        """Réaffiche les raccourcis."""
        for (pkey, mkey, d, kind), btn in self.buttons.items():
            text = self.data["profiles"][pkey][mkey][str(d)][kind]
            btn.set_label(pretty_action(pkey, text))
            btn.set_tooltip_text(text if pkey in XPLANE_PROFILES and text else None)

    def set_status(self, text):
        self.status.set_text(text)

    def save(self):
        """Écriture atomique : le script ne lit jamais un fichier à moitié écrit."""
        folder = os.path.dirname(CONFIG_PATH)
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, CONFIG_PATH)
        self.set_status(_("Enregistré. Le script applique le changement tout seul."))

    def on_clear(self, _btn, pkey, mkey, d, kind):
        self.data["profiles"][pkey][mkey][str(d)][kind] = ""
        self.refresh()
        self.save()

    def on_copy_profile(self, _btn, src, dst):
        names = {k: label for k, label, _p in PROFILES}
        dlg = Gtk.MessageDialog(transient_for=self, modal=True,
                                message_type=Gtk.MessageType.QUESTION,
                                buttons=Gtk.ButtonsType.OK_CANCEL,
                                text=_("Copier les raccourcis de {src} dans {dst} ?").format(
                                    src=names[src], dst=names[dst]))
        dlg.format_secondary_text(_("Les raccourcis actuels de {dst} (normal et B9 maintenu) "
                                    "seront remplacés.").format(dst=names[dst]))
        ok = dlg.run() == Gtk.ResponseType.OK
        dlg.destroy()
        if not ok:
            return
        for mkey, _title in MAPPINGS:
            self.data["profiles"][dst][mkey] = json.loads(
                json.dumps(self.data["profiles"][src][mkey]))
        self.refresh()
        self.save()

    def on_threshold(self, spin):
        self.data["long_press_s"] = round(spin.get_value(), 2)
        self.save()

    def on_layer_toggled(self, check):
        self.data["layer"]["enabled"] = check.get_active()
        self.save()

    def on_game_toggled(self, check):
        self.data["game_filter"]["enabled"] = check.get_active()
        self.save()

    def on_invert_toggled(self, check):
        self.data["layer"]["pressed_when_set"] = not check.get_active()
        self.save()

    def pick_from_list(self):
        """Choix d'une touche dans une liste, avec cases pour Ctrl / Maj / Alt / Super."""
        dlg = Gtk.Dialog(title=_("Choisir une touche"), transient_for=self, modal=True)
        dlg.add_button(_("Annuler"), Gtk.ResponseType.CANCEL)
        dlg.add_button(_("Valider"), Gtk.ResponseType.OK)
        area = dlg.get_content_area()
        area.set_spacing(10)
        area.set_border_width(12)

        area.pack_start(Gtk.Label(label=_("Modificateurs à maintenir :"), xalign=0), False, False, 0)
        row = Gtk.Box(spacing=14)
        checks = {}
        for name, label in (("ctrl", "Ctrl"), ("shift", "Maj"), ("alt", "Alt"), ("super", "Super")):
            checks[name] = Gtk.CheckButton(label=_(label))
            row.pack_start(checks[name], False, False, 0)
        area.pack_start(row, False, False, 0)

        area.pack_start(Gtk.Label(label=_("Touche :"), xalign=0), False, False, 0)
        combo = Gtk.ComboBoxText()
        for key, label in KEY_CHOICES:
            combo.append(key, label)
        combo.set_active(0)
        area.pack_start(combo, False, False, 0)

        dlg.show_all()
        response = dlg.run()
        result = None
        if response == Gtk.ResponseType.OK:
            key = combo.get_active_id()
            if key:
                mods = [n for n in ("ctrl", "shift", "alt", "super") if checks[n].get_active()]
                result = "+".join(mods + [key])
        dlg.destroy()
        return result

    def pick_xplane_command(self, pkey, current):
        """Choix d'une commande X-Plane : liste des commandes courantes, ou saisie libre.
        Retourne la commande, "" pour rien, ou None si annulé."""
        dlg = Gtk.Dialog(title=_("Choisir une commande X-Plane"), transient_for=self, modal=True)
        dlg.add_button(_("Annuler"), Gtk.ResponseType.CANCEL)
        dlg.add_button(_("Valider"), Gtk.ResponseType.OK)
        area = dlg.get_content_area()
        area.set_spacing(8)
        area.set_border_width(12)

        area.pack_start(Gtk.Label(label=_("Commandes courantes du pilote automatique :"), xalign=0),
                        False, False, 0)
        combo = Gtk.ComboBoxText()
        for cmd, label in XP_COMMANDS:
            combo.append(cmd, label)
        area.pack_start(combo, False, False, 0)

        area.pack_start(Gtk.Label(label=_("Commande X-Plane (modifiable) :"), xalign=0), False, False, 0)
        entry = Gtk.Entry()
        entry.set_width_chars(46)
        entry.set_placeholder_text("sim/autopilot/heading_up")
        entry.set_text(current or "")
        area.pack_start(entry, False, False, 0)
        if current in XP_LABELS:
            combo.set_active_id(current)
        combo.connect("changed", lambda c: entry.set_text(c.get_active_id() or entry.get_text()))

        hint = Gtk.Label(xalign=0)
        hint.set_line_wrap(True)
        hint.set_max_width_chars(60)
        hint.set_text(_("Avion complexe (ex. Zibo 737) : il peut avoir ses propres commandes ; tapez "
                        "alors leur nom. Dans X-Plane, Settings > Keyboard montre le nom des commandes."))
        area.pack_start(hint, False, False, 0)

        test = Gtk.Button(label=_("Essayer maintenant dans X-Plane"))
        area.pack_start(test, False, False, 0)
        feedback = Gtk.Label(xalign=0)
        feedback.set_line_wrap(True)
        feedback.set_max_width_chars(60)
        area.pack_start(feedback, False, False, 0)

        def check(text):
            """Message d'erreur, d'avertissement, ou "" si tout va bien."""
            if text and not XP_CMD_RE.match(text):
                return _("Nom invalide : une commande ressemble à sim/autopilot/heading_up "
                         "(sans espace).")
            known = xplane_known_commands()
            if text and known and text not in known:
                return _("Attention : cette commande n'est pas dans la liste officielle de X-Plane "
                         "(faute de frappe ? ou commande propre à un avion).")
            return ""

        def on_test(_b):
            text = entry.get_text().strip()
            problem = check(text)
            if not text or (problem and not XP_CMD_RE.match(text)):
                feedback.set_text(problem or _("Choisissez ou tapez d'abord une commande."))
                return
            try:
                send_xplane(self.data["profiles"][pkey].get("udp_port", XPLANE_PORT), text)
                feedback.set_text(_("Envoyée. Si rien ne bouge dans X-Plane : vérifiez qu'un vol est "
                                    "en cours et « Accept incoming connections » (Settings > Network).")
                                  + ("\n" + problem if problem else ""))
            except OSError as exc:
                feedback.set_text(_("Envoi impossible : {exc}").format(exc=exc))
        test.connect("clicked", on_test)

        dlg.show_all()
        result = None
        while True:
            if dlg.run() != Gtk.ResponseType.OK:
                break
            text = entry.get_text().strip()
            if text and not XP_CMD_RE.match(text):
                feedback.set_text(check(text))
                continue                                 # on laisse corriger
            result = text
            break
        dlg.destroy()
        return result

    def on_capture(self, _btn, pkey, mkey, d, kind):
        if pkey in XPLANE_PROFILES:
            picked = self.pick_xplane_command(pkey, self.data["profiles"][pkey][mkey][str(d)][kind])
            if picked is not None:
                self.data["profiles"][pkey][mkey][str(d)][kind] = picked
                self.refresh()
                self.save()
            return
        result = []
        if ecodes is None:                       # python3-evdev absent : seule la liste est possible
            picked = self.pick_from_list()
            if picked:
                result.append(picked)
        else:
            dlg = Gtk.MessageDialog(transient_for=self, modal=True,
                                    message_type=Gtk.MessageType.INFO,
                                    buttons=Gtk.ButtonsType.CANCEL,
                                    text=_("Appuyez sur la combinaison de touches…"))
            dlg.format_secondary_text(_("Maintenez Ctrl / Maj / Alt si besoin, puis appuyez sur la touche.\n"
                                        "Échap : annuler. Une touche manque sur votre clavier ?\n"
                                        "Utilisez « Choisir dans une liste… »."))
            dlg.add_button(_("Choisir dans une liste…"), 1)

            def on_key(_w, ev):
                code = ev.hardware_keycode - 8          # X11 : code clavier = code evdev + 8
                if code in MODIFIER_CODES:
                    return True                          # on attend la vraie touche
                mods = [name for name, mask in MODIFIERS if ev.state & mask]
                if code == 1 and not mods:               # Échap seul = annuler
                    dlg.response(Gtk.ResponseType.CANCEL)
                    return True
                name = ecodes.KEY.get(code)
                if isinstance(name, (list, tuple)):
                    name = name[0]
                if not name or not name.startswith("KEY_"):
                    return True                          # touche inconnue : on ignore
                result.append("+".join(mods + [name[4:].lower()]))
                dlg.response(Gtk.ResponseType.OK)
                return True

            dlg.connect("key-press-event", on_key)
            response = dlg.run()
            dlg.destroy()
            if response == 1 and not result:
                picked = self.pick_from_list()
                if picked:
                    result.append(picked)
        if result:
            self.data["profiles"][pkey][mkey][str(d)][kind] = result[0]
            self.refresh()
            self.save()
            if set(result[0].split("+")) in RESERVED_COMBOS:
                self.set_status(_("Enregistré, mais attention : {combo} est aussi envoyé par un bouton "
                                  "de l'écran de la manette des gaz (selon sa programmation).")
                                .format(combo=pretty(result[0])))

    # ======================= onglet Script ===============================
    def build_script_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_border_width(10)

        self.state = Gtk.Label(xalign=0)
        box.pack_start(self.state, False, False, 0)

        self.msg = Gtk.Label(xalign=0)
        self.msg.set_line_wrap(True)
        self.msg.set_max_width_chars(52)
        box.pack_start(self.msg, False, False, 0)

        row = Gtk.Box(spacing=8, homogeneous=True)
        self.btn_start = Gtk.Button(label=_("Démarrer"))
        self.btn_stop = Gtk.Button(label=_("Arrêter"))
        self.btn_restart = Gtk.Button(label=_("Redémarrer"))
        self.btn_start.connect("clicked", self.on_start)
        self.btn_stop.connect("clicked", self.on_stop)
        self.btn_restart.connect("clicked", self.on_restart)
        for b in (self.btn_start, self.btn_stop, self.btn_restart):
            row.pack_start(b, True, True, 0)
        box.pack_start(row, False, False, 0)

        auto = Gtk.Box(spacing=10)
        auto.pack_start(Gtk.Label(label=_("Lancer automatiquement à l'ouverture de session"),
                                  xalign=0), True, True, 0)
        self.switch = Gtk.Switch()
        self.switch.set_active(autostart_enabled())
        self.switch.connect("notify::active", self.on_autostart)
        auto.pack_start(self.switch, False, False, 0)
        box.pack_start(auto, False, False, 0)

        self.tray_check = Gtk.CheckButton(
            label=_("Afficher l'icône dans la barre des tâches quand le script tourne"))
        self.tray_check.set_active(bool(self.data["tray_icon"]["enabled"]))
        self.tray_check.connect("toggled", self.on_tray_toggled)
        box.pack_start(self.tray_check, False, False, 0)
        return box

    def launch(self):
        proc = start()
        if proc is not None:
            self.children.append(proc)

    def on_start(self, _b):
        self.launch()
        self.tick()

    def on_stop(self, _b):
        stop()
        self.tick()

    def on_restart(self, _b):
        stop()
        self.launch()
        self.tick()

    def on_tray_toggled(self, check):
        enabled = check.get_active()
        self.data["tray_icon"]["enabled"] = enabled
        self.save()
        self.on_tray_changed(enabled)

    def on_autostart(self, switch, _param):
        try:
            set_autostart(switch.get_active())
        except OSError as exc:
            self.msg.set_text(_("Impossible de modifier le démarrage automatique : {exc}").format(exc=exc))

    # ======================= onglet Installation =========================
    def build_install_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(10)

        intro = Gtk.Label(
            label=_("Pour un Linux neuf (ou après avoir déplacé ce dossier) : le bouton ci-dessous "
                    "installe les composants système (mot de passe demandé, une seule fois), "
                    "active le lancement automatique, crée l'icône du bureau et l'entrée du menu. "
                    "Le stick n'est jamais ouvert pendant l'installation."), xalign=0)
        intro.set_line_wrap(True)
        intro.set_max_width_chars(60)
        box.pack_start(intro, False, False, 0)

        self.check_labels = []
        for _check in install_checks():
            lab = Gtk.Label(xalign=0)
            self.check_labels.append(lab)
            box.pack_start(lab, False, False, 0)

        self.btn_install = Gtk.Button(label=_("Tout installer / réparer (mot de passe demandé)"))
        self.btn_install.connect("clicked", self.on_install)
        box.pack_start(self.btn_install, False, False, 0)

        btn_icon = Gtk.Button(label=_("Créer l'icône sur le bureau et l'entrée du menu"))
        btn_icon.connect("clicked", self.on_icon)
        box.pack_start(btn_icon, False, False, 0)

        self.log_view = Gtk.TextView()
        self.log_view.set_editable(False)
        self.log_view.set_cursor_visible(False)
        self.log_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        scroll = Gtk.ScrolledWindow()
        scroll.set_min_content_height(130)
        scroll.add(self.log_view)
        box.pack_start(scroll, True, True, 0)

        self.btn_uninstall = Gtk.Button(label=_("Tout désinstaller… (mot de passe demandé)"))
        self.btn_uninstall.connect("clicked", self.on_uninstall)
        box.pack_start(self.btn_uninstall, False, False, 0)

        version = Gtk.Label(xalign=0)
        version.set_markup("<small>" + GLib.markup_escape_text(
            _("HAT 2 Flightdeck, version {version} – par {author} – licence MIT").format(
                version=APP_VERSION, author=APP_AUTHOR))
            + "</small>")
        box.pack_end(version, False, False, 0)

        row = Gtk.Box(spacing=8, homogeneous=True)
        btn_export = Gtk.Button(label=_("Exporter mes réglages…"))
        btn_import = Gtk.Button(label=_("Importer des réglages…"))
        btn_export.connect("clicked", self.on_export)
        btn_import.connect("clicked", self.on_import)
        row.pack_start(btn_export, True, True, 0)
        row.pack_start(btn_import, True, True, 0)
        box.pack_start(row, False, False, 0)
        return box

    def log(self, text):
        buf = self.log_view.get_buffer()
        buf.insert(buf.get_end_iter(), text)
        buf.place_cursor(buf.get_end_iter())
        self.log_view.scroll_mark_onscreen(buf.get_insert())

    def on_install(self, _b):
        self.run_root(ROOT_SCRIPT, uninstall=False)

    def on_uninstall(self, _b):
        """Demande confirmation, arrête le script, puis retire tout ce que HAT 2 a installé."""
        dlg = Gtk.MessageDialog(transient_for=self, modal=True,
                                message_type=Gtk.MessageType.WARNING,
                                buttons=Gtk.ButtonsType.OK_CANCEL,
                                text=_("Désinstaller HAT 2 de cet ordinateur ?"))
        dlg.format_secondary_text(_(
            "Seront retirés : le lancement automatique, l'icône du bureau, l'entrée du menu, "
            "la règle udev du stick et le groupe « {group} ». Le script sera arrêté.\n\n"
            "Seront gardés : le dossier de HAT 2 (à effacer vous-même ensuite si vous voulez), "
            "le module uinput et les paquets Python (d'autres programmes peuvent s'en servir), "
            "et les autres règles udev.").format(group=GROUP))
        check = Gtk.CheckButton(label=_("Effacer aussi mes réglages (raccourcis) et le journal"))
        dlg.get_message_area().pack_start(check, False, False, 0)
        dlg.show_all()
        ok = dlg.run() == Gtk.ResponseType.OK
        self.remove_settings = check.get_active()
        dlg.destroy()
        if ok:
            self.run_root(ROOT_UNINSTALL_SCRIPT, uninstall=True)

    def run_root(self, script, uninstall):
        """Exécute l'étape « système » (installation ou désinstallation) avec pkexec."""
        if self.install_proc is not None:
            return
        self.uninstalling = uninstall
        self.log_view.get_buffer().set_text("")
        if uninstall:
            stop()
            self.log(_("Script arrêté.\n"))
        self.log(_("Demande du mot de passe administrateur…\n"))
        try:
            self.install_proc = subprocess.Popen(
                ["pkexec", "/bin/sh", "-c", script, "sh", getpass.getuser()],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        except OSError as exc:
            self.log(_("Impossible de lancer pkexec ({exc}).\n"
                       "Installez-le avec :  sudo apt install pkexec\n"
                       "ou suivez les commandes du fichier REINSTALLATION_HAT2.txt.\n").format(exc=exc))
            return
        self.btn_install.set_sensitive(False)
        self.btn_uninstall.set_sensitive(False)
        GLib.io_add_watch(self.install_proc.stdout.fileno(), GLib.IO_IN | GLib.IO_HUP,
                          self.on_install_output)

    def on_install_output(self, fd, _condition):
        data = os.read(fd, 4096)
        if data:
            self.log(data.decode("utf-8", "replace"))
            return True                                  # on continue à écouter
        code = self.install_proc.wait()
        self.install_proc = None
        self.btn_install.set_sensitive(True)
        self.btn_uninstall.set_sensitive(True)
        if code == 0 and self.uninstalling:
            self.finish_user_uninstall()
        elif code == 0:
            self.finish_user_install()
        elif code in (126, 127):
            self.log(_("\nAuthentification annulée ou refusée : rien n'a été modifié.\n"))
        elif self.uninstalling:
            self.log(_("\nLa désinstallation a échoué (code {code}). Lisez les messages "
                       "ci-dessus.\n").format(code=code))
        else:
            self.log(_("\nL'installation a échoué (code {code}). Lisez les messages ci-dessus "
                       "(connexion Internet nécessaire pour télécharger python3-evdev).\n").format(code=code))
        self.tick()
        return False

    def finish_user_install(self):
        """Partie « utilisateur » : aucune permission spéciale requise."""
        try:
            set_autostart(True)
            self.switch.set_active(True)
            self.log(_("\nLancement automatique activé.\n"))
            self.log(_("Icône créée : {path}\n").format(path=create_desktop_launcher()))
            self.log(_("Entrée du menu créée : {path}\n").format(path=create_menu_entry()))
            if not os.path.exists(CONFIG_PATH):
                self.save()
        except OSError as exc:
            self.log(_("\nÉtape finale incomplète : {exc}\n").format(exc=exc))
        self.log(_("\nTerminé. IMPORTANT : fermez votre session puis rouvrez-la, et "
                   "débranchez/rebranchez le stick, pour que les droits d'accès prennent effet.\n"))

    def finish_user_uninstall(self):
        """Partie « utilisateur » de la désinstallation (aucune permission spéciale requise)."""
        try:
            for path in remove_user_files(self.remove_settings):
                self.log(_("Retiré : {path}\n").format(path=path))
        except OSError as exc:
            self.log(_("\nÉtape finale incomplète : {exc}\n").format(exc=exc))
        self.switch.set_active(False)
        self.log(_("\nDésinstallation terminée. Fermez votre session puis rouvrez-la pour qu'elle "
                   "soit complète. Vous pouvez ensuite effacer le dossier {folder}.\n"
                   "Pour réinstaller : relancez hat2_pa_config.py, onglet Installation.\n")
                 .format(folder=HERE))

    def on_icon(self, _b):
        try:
            self.log(_("Icône créée : {path}\n").format(path=create_desktop_launcher()))
            self.log(_("Entrée du menu créée : {path}\n").format(path=create_menu_entry()))
        except OSError as exc:
            self.log(_("Impossible de créer l'icône : {exc}\n").format(exc=exc))
        self.tick()

    def on_export(self, _b):
        dlg = Gtk.FileChooserDialog(title=_("Exporter mes réglages"), transient_for=self,
                                    action=Gtk.FileChooserAction.SAVE)
        dlg.add_buttons(_("Annuler"), Gtk.ResponseType.CANCEL, _("Enregistrer"), Gtk.ResponseType.OK)
        dlg.set_current_name("hat2-reglages.json" if LANG == "fr" else "hat2-settings.json")
        dlg.set_do_overwrite_confirmation(True)
        if dlg.run() == Gtk.ResponseType.OK:
            target = dlg.get_filename()
            try:
                self.save()
                shutil.copyfile(CONFIG_PATH, target)
                self.log(_("Réglages exportés vers {path}\n").format(path=target))
            except OSError as exc:
                self.log(_("Export impossible : {exc}\n").format(exc=exc))
        dlg.destroy()

    def on_import(self, _b):
        dlg = Gtk.FileChooserDialog(title=_("Importer des réglages"), transient_for=self,
                                    action=Gtk.FileChooserAction.OPEN)
        dlg.add_buttons(_("Annuler"), Gtk.ResponseType.CANCEL, _("Ouvrir"), Gtk.ResponseType.OK)
        if dlg.run() == Gtk.ResponseType.OK:
            source = dlg.get_filename()
            try:
                check_settings_file(source)
                os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
                tmp = CONFIG_PATH + ".import.tmp"
                shutil.copyfile(source, tmp)
                os.replace(tmp, CONFIG_PATH)
                self.reload_settings()
                self.log(_("Réglages importés depuis {path}\n").format(path=source))
            except (OSError, ValueError) as exc:
                self.log(_("Import impossible : {exc}\n").format(exc=exc))
        dlg.destroy()

    def reload_settings(self):
        self.data = load()
        self.layer_check.set_active(bool(self.data["layer"]["enabled"]))
        self.invert_check.set_active(not self.data["layer"]["pressed_when_set"])
        self.game_check.set_active(bool(self.data["game_filter"]["enabled"]))
        self.tray_check.set_active(bool(self.data["tray_icon"]["enabled"]))
        self.spin.set_value(self.data["long_press_s"])
        for pkey, spin in self.port_spins.items():
            spin.set_value(self.data["profiles"][pkey].get("udp_port", XPLANE_PORT))
        self.refresh()

    # ======================= rafraîchissement ============================
    def tick(self, running=None):
        self.children = [c for c in self.children if c.poll() is None]   # évite les zombies
        if running is None:
            running = bool(script_pids())
        if running:
            self.state.set_markup("<span foreground='#3fb950'>●</span>  <b>" + _("Script en marche") + "</b>")
        else:
            self.state.set_markup("<span foreground='#f85149'>●</span>  <b>" + _("Script arrêté") + "</b>")
        self.btn_start.set_sensitive(not running)
        self.btn_stop.set_sensitive(running)
        self.btn_restart.set_sensitive(running)
        last = last_log_line()
        self.msg.set_text(_("Dernier message : {msg}").format(msg=last) if last else "")
        if self.get_visible():                             # inutile de tout vérifier fenêtre cachée
            self.show_detected(detect_game(self.data["profiles"]))
            for lab, (text, ok) in zip(self.check_labels, install_checks()):
                mark = ("<span foreground='#3fb950'>✔</span>" if ok
                        else "<span foreground='#f85149'>✘</span>")
                lab.set_markup(f"{mark}  {GLib.markup_escape_text(text)}")


    def show_detected(self, key):
        """Affiche le simulateur lancé et ouvre son onglet quand il vient d'être détecté."""
        if key == self.detected:
            return
        self.detected = key
        for index, (pkey, plabel, _proc) in enumerate(PROFILES):
            if pkey == key:
                self.detected_label.set_markup(
                    "<span foreground='#3fb950'>●</span>  "
                    + _("Simulateur lancé : <b>{name}</b> (ses raccourcis sont utilisés)").format(
                        name=GLib.markup_escape_text(plabel)))
                self.sim_tabs.set_current_page(index)
                return
        self.detected_label.set_markup(
            "<span foreground='#8b949e'>●</span>  " + GLib.markup_escape_text(
                _("Aucun simulateur lancé (choisissez l'onglet du simulateur à régler)")))


class Tray:
    """Icône de la zone de notification (XApp sous Cinnamon, icône GTK classique sinon)."""

    TOOLTIP = _("HAT 2 – script actif (cliquer pour ouvrir)")

    def __init__(self, on_open, on_stop, on_quit):
        menu = Gtk.Menu()
        for label, callback in ((_("Ouvrir HAT 2…"), on_open),
                                (_("Arrêter le script"), on_stop),
                                (None, None),
                                (_("Quitter (icône et fenêtre)"), on_quit)):
            if label is None:
                item = Gtk.SeparatorMenuItem()
            else:
                item = Gtk.MenuItem(label=label)
                item.connect("activate", lambda _i, cb=callback: cb())
            menu.append(item)
        menu.show_all()
        try:
            gi.require_version("XApp", "1.0")
            from gi.repository import XApp
            self.icon = XApp.StatusIcon()
            self.icon.set_name("hat2-pa")
            self.icon.set_icon_name(TRAY_ICON_NAME)
            self.icon.set_tooltip_text(self.TOOLTIP)
            self.icon.set_secondary_menu(menu)                       # clic droit
            self.icon.connect("activate", lambda _i, _button, _time: on_open())   # clic gauche
        except (ValueError, ImportError):                            # XApp absent : icône GTK classique
            self.icon = Gtk.StatusIcon.new_from_icon_name(TRAY_ICON_NAME)
            self.icon.set_tooltip_text(self.TOOLTIP)
            self.icon.connect("activate", lambda _i: on_open())
            self.icon.connect("popup-menu",
                              lambda i, button, t: menu.popup(None, None, Gtk.StatusIcon.position_menu,
                                                              i, button, t))
        self.set_visible(False)

    def set_visible(self, visible):
        self.icon.set_visible(bool(visible))


class HatApp(Gtk.Application):
    """Une seule instance : l'icône et la fenêtre vivent dans le même programme.
    Relancer le programme (icône du bureau, clic sur l'icône) ré-affiche simplement la fenêtre."""

    IDLE_QUIT_S = 20          # sans fenêtre ni script actif pendant 20 s : le programme se ferme

    def __init__(self):
        super().__init__(application_id="fr.hat2.pa.config",
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.win = None
        self.tray = None
        self.tray_enabled = True
        self.idle_since = None

    def set_tray_enabled(self, enabled):
        self.tray_enabled = bool(enabled)
        self.on_tick()

    def do_command_line(self, command_line):
        tray_only = "--tray" in command_line.get_arguments()
        if self.tray is None:                              # premier lancement = instance principale
            self.hold()
            self.tray_enabled = bool(load()["tray_icon"]["enabled"])
            self.tray = Tray(self.show_window, self.stop_script, self.quit)
            try:        # répare les chemins (démarrage automatique, icône) si le dossier a été déplacé
                if autostart_enabled() and not autostart_up_to_date():
                    set_autostart(True)
                if not desktop_launcher_up_to_date():
                    create_desktop_launcher()
                if not menu_entry_up_to_date():            # entrée du menu absente ou ancienne
                    create_menu_entry()
            except OSError:
                pass
            GLib.timeout_add_seconds(1, self.on_tick)
        if not tray_only:
            self.show_window()
        return 0

    def show_window(self):
        if self.win is None:
            self.win = App(on_tray_changed=self.set_tray_enabled)
            self.add_window(self.win)
            self.win.connect("delete-event", lambda w, _e: w.hide_on_delete())   # fermer = cacher
        self.win.show_all()
        self.win.present()
        self.win.tick()

    def stop_script(self):
        stop()
        self.on_tick()

    def on_tick(self):
        running = bool(script_pids())
        keep_icon = running and self.tray_enabled
        self.tray.set_visible(keep_icon)                   # l'icône n'existe que script actif
        if self.win is not None:
            self.win.tick(running)
        window_open = self.win is not None and self.win.get_visible()
        if keep_icon or window_open:
            self.idle_since = None
        elif self.idle_since is None:
            self.idle_since = time.monotonic()
        elif time.monotonic() - self.idle_since > self.IDLE_QUIT_S:
            self.quit()
        return True                                        # continue à se rafraîchir


def main():
    Gtk.Window.set_default_icon_name(TRAY_ICON_NAME)     # icône de toutes les fenêtres
    app = HatApp()
    sys.exit(app.run(sys.argv))


if __name__ == "__main__":
    main()
