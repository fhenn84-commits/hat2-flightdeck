#!/usr/bin/env python3
"""
HAT 2 (Turtle Beach VelocityOne Flightdeck) -> raccourcis clavier (uinput) ou commandes X-Plane (UDP).

- Tourne en espace utilisateur (session Cinnamon), jamais en root.
- hidraw ouvert en LECTURE SEULE, non bloquante : aucun write, aucun grab.
- Clavier virtuel uinput : seul ce périphérique est créé, le stick reste intact.
- Un jeu de raccourcis par simulateur (profils « MSFS 2020 », « MSFS 2024 » et « X-Plane 12 ») :
  le script détecte tout seul quel simulateur est lancé (FlightSimulator.exe,
  FlightSimulator2024.exe ou X-Plane-x86_64) et utilise ses raccourcis. Aucun simulateur lancé =
  rien n'est envoyé, donc aucune interférence avec un autre jeu (mapping.json : game_filter).
- MSFS : des touches clavier (clavier virtuel uinput).
  X-Plane 12 : des COMMANDES X-Plane (ex. sim/autopilot/heading_up) envoyées en UDP local
  (message « CMND » vers 127.0.0.1, port 49000 par défaut). Aucun raccourci clavier, aucun
  conflit avec les touches de X-Plane, fonctionne même si la fenêtre de X-Plane n'a pas le focus.
  Aucune manette virtuelle n'est créée : les réglages de manettes de X-Plane ne sont pas touchés.
- Couche optionnelle : tant que le bouton B9 est maintenu, le HAT 2 utilise un autre
  jeu de raccourcis (réglé dans l'utilitaire, onglet « B9 maintenu »).
- Les raccourcis sont lus dans ~/.config/hat2-pa/mapping.json (édité avec
  hat2_pa_config.py) et RECHARGÉS AUTOMATIQUEMENT quand le fichier change :
  on peut modifier les touches en plein vol, sans rien redémarrer.
- Une seule copie du script à la fois (fichier verrou) : une deuxième copie lancée par
  erreur s'arrête aussitôt, pour qu'aucun raccourci ne soit envoyé deux fois.

Usage :
  python3 hat2_pa.py --list            # liste les nodes hidraw
  python3 hat2_pa.py --probe           # montre quel node réagit au HAT 2
  python3 hat2_pa.py --buttons         # trouve où se cache un bouton (ex. B9) dans les données
  python3 hat2_pa.py --dry             # affiche les actions sans envoyer de touches
  python3 hat2_pa.py                   # mode normal
  python3 hat2_pa.py --path /dev/hidraw7
  python3 hat2_pa.py --xp-cmd sim/autopilot/heading_up   # test : envoie 1 commande à X-Plane
"""
import argparse
import fcntl
import glob
import json
import os
import re
import select
import signal
import socket
import sys
import time

from evdev import UInput, ecodes

from hat2_i18n import APP_VERSION, _   # textes en français ou en anglais selon la langue du système

# --------------------------------------------------------------------------
# CONFIGURATION DU MATÉRIEL (déjà réglée d'après --list et --probe)
# --------------------------------------------------------------------------
VENDOR_ID = 0x10F5        # Turtle Beach
PRODUCT_ID = 0x7084       # le STICK (le throttle est 0x7085)
NAME_HINT = ""            # sous-chaîne du nom HID, "" = pas de filtre
PHYS_HINT = "input0"      # interface du stick qui porte le HAT 2 (vue avec --probe)

REPORT_SIZE = 55          # taille réellement lue (vue avec --probe)
HAT_INDEX = 18
DEFAULT_LONG_PRESS_S = 0.4

# Timing des raccourcis envoyés (secondes). Les jeux ne lisent le clavier qu'une
# fois par image : le modificateur (Ctrl...) doit être enfoncé AVANT la touche,
# et la touche tenue assez longtemps pour être vue.
MOD_DELAY_S = 0.06        # pause entre Ctrl enfoncé et la touche
HOLD_S = 0.12             # durée pendant laquelle la touche reste enfoncée
MODIFIER_CODES = {29, 97, 42, 54, 56, 100, 125, 126}   # Ctrl, Maj, Alt, Alt Gr, Super

# 1 = Haut, 5 = Bas, 7 = Gauche, 3 = Droite
DIRECTIONS = (1, 5, 7, 3)
CONFIG_PATH = os.path.expanduser("~/.config/hat2-pa/mapping.json")
# Fichier verrou « une seule copie du script » : rangé dans le dossier temporaire de la
# session (/run/user/<uid>), sinon dans ~/.cache. Le verrou disparaît tout seul quand le
# script s'arrête, même s'il plante : jamais de verrou « oublié » à effacer à la main.
# Journal (écrit par le démarrage automatique et par l'utilitaire). Au-delà de LOG_MAX_BYTES,
# il est déplacé dans hat2-pa.log.1 (l'ancien .1 est effacé) : jamais plus de 2 Mo en tout.
LOG_PATH = os.path.expanduser("~/.cache/hat2-pa.log")
LOG_MAX_BYTES = 1_000_000
LOCK_PATH = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or os.path.expanduser("~/.cache"),
                         "hat2-pa.lock")

# Simulateurs reconnus : (clé dans mapping.json, nom affiché, programme du jeu).
# Le premier sert aussi de profil par défaut quand le filtre « jeu lancé » est désactivé.
# Doit rester identique à PROFILES dans hat2_pa_config.py.
PROFILES = (("msfs2020", "MSFS 2020", "FlightSimulator.exe"),
            ("msfs2024", "MSFS 2024", "FlightSimulator2024.exe"),
            ("xplane12", "X-Plane 12", "X-Plane-x86_64"))
# Profils qui envoient des commandes X-Plane (UDP) au lieu de touches clavier.
XPLANE_PROFILES = {"xplane12"}
XPLANE_HOST = "127.0.0.1"   # X-Plane tourne sur ce même ordinateur
XPLANE_PORT = 49000         # « Port we receive on » de X-Plane (Réglages > Réseau)
XP_CMD_RE = re.compile(r"^[A-Za-z0-9_.\-]+(/[A-Za-z0-9_.\-]+)+$")   # ex. sim/autopilot/heading_up
# --------------------------------------------------------------------------

ALIASES = {
    "ctrl": "LEFTCTRL", "shift": "LEFTSHIFT", "alt": "LEFTALT",
    "super": "LEFTMETA", "esc": "ESC", "enter": "ENTER", "space": "SPACE",
    "tab": "TAB", "up": "UP", "down": "DOWN", "left": "LEFT", "right": "RIGHT",
}


def parse_combo(text):
    """'ctrl+shift+z' -> (texte, [KEY_LEFTCTRL, KEY_LEFTSHIFT, KEY_Z]). Vide -> (texte, None)."""
    text = (text or "").strip()
    if not text:
        return ("", None)
    codes = []
    for part in text.lower().split("+"):
        name = "KEY_" + ALIASES.get(part, part).upper()
        if name not in ecodes.ecodes:
            raise ValueError(_("Touche inconnue dans '{text}' : {part}").format(text=text, part=part))
        codes.append(ecodes.ecodes[name])
    return (text, codes)


def parse_command(text):
    """'sim/autopilot/heading_up' -> (texte, texte). Vide -> (texte, None)."""
    text = (text or "").strip()
    if not text:
        return ("", None)
    if not XP_CMD_RE.match(text):
        raise ValueError(_("Commande X-Plane invalide : '{text}' (exemple : sim/autopilot/heading_up)")
                         .format(text=text))
    return (text, text)


def xplane_port(value):
    port = int(value if value not in (None, "") else XPLANE_PORT)
    if not 1 <= port <= 65535:
        raise ValueError(_("udp_port doit être entre 1 et 65535"))
    return port


def send_xplane(sock, port, command):
    """Envoie UNE commande à X-Plane : « CMND » + octet nul + nom de la commande."""
    sock.sendto(b"CMND\0" + command.encode("ascii") + b"\0", (XPLANE_HOST, port))


def default_config():
    def empty():
        return {str(d): {"short": "", "long": ""} for d in DIRECTIONS}
    return {"long_press_s": DEFAULT_LONG_PRESS_S,
            # B9 : octet 21, bit 1 du report (trouvé avec --buttons)
            "layer": {"enabled": False, "byte": 21, "mask": 1, "pressed_when_set": True},
            "game_filter": {"enabled": True},
            "profiles": {key: dict({"process": proc, "mapping": empty(), "mapping_layer": empty()},
                                   **({"udp_port": XPLANE_PORT} if key in XPLANE_PROFILES else {}))
                         for key, _label, proc in PROFILES}}


def raw_profile(data, key):
    """Réglages bruts d'un simulateur. Compatibilité : un ancien fichier (sans « profiles »)
    avait ses raccourcis à la racine ; ils deviennent ceux de MSFS 2020."""
    profiles = data.get("profiles")
    if isinstance(profiles, dict):
        return profiles.get(key) or {}
    if key == PROFILES[0][0]:
        old = {"mapping": data.get("mapping"), "mapping_layer": data.get("mapping_layer")}
        proc = (data.get("game_filter") or {}).get("process")
        if proc:
            old["process"] = proc
        return old
    return {}


class Config:
    """Lit mapping.json et le relit tout seul dès que le fichier change."""

    def __init__(self, path):
        self.path = path
        self.mtime = None
        self.long_s = DEFAULT_LONG_PRESS_S
        self.profiles = {}    # clé -> {"label", "process", "xplane", "port", "acts", "acts_layer"}
        self.layer = None     # None = couche désactivée
        self.filter_on = True # False = envoyer les touches même sans simulateur lancé
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(default_config(), f, indent=2)
            print(_("Fichier de configuration créé : {path}").format(path=path), flush=True)
        self._load()          # au démarrage, une erreur est fatale (message clair)

    def _load(self):
        st = os.stat(self.path)
        with open(self.path, encoding="utf-8") as f:
            data = json.load(f)
        long_s = float(data.get("long_press_s", DEFAULT_LONG_PRESS_S))
        if not 0.1 <= long_s <= 3.0:
            raise ValueError(_("long_press_s doit être entre 0.1 et 3.0"))
        def build(mapping, parse):
            res = {}
            for d in DIRECTIONS:
                entry = (mapping or {}).get(str(d), {})
                res[d] = [parse(entry.get("short")), parse(entry.get("long"))]
            return res

        profiles = {}
        for key, label, default_proc in PROFILES:
            raw_p = raw_profile(data, key)
            xplane = key in XPLANE_PROFILES
            parse = parse_command if xplane else parse_combo
            profiles[key] = {"label": label,
                             "process": str(raw_p.get("process") or default_proc).strip(),
                             "xplane": xplane,
                             "port": xplane_port(raw_p.get("udp_port")) if xplane else None,
                             "acts": build(raw_p.get("mapping"), parse),
                             "acts_layer": build(raw_p.get("mapping_layer"), parse)}
        layer = None
        raw = data.get("layer") or {}
        if raw.get("enabled"):
            byte, mask = int(raw.get("byte", 21)), int(raw.get("mask", 1))
            if not 0 <= byte < REPORT_SIZE:
                raise ValueError(_("layer.byte doit être entre 0 et {max}").format(max=REPORT_SIZE - 1))
            if not 1 <= mask <= 255:
                raise ValueError(_("layer.mask doit être entre 1 et 255"))
            layer = {"byte": byte, "mask": mask,
                     "pressed_when_set": bool(raw.get("pressed_when_set", True))}
        filter_on = bool((data.get("game_filter") or {}).get("enabled", True))
        # tout est valide : on applique d'un seul coup
        self.long_s, self.profiles, self.layer, self.filter_on, self.mtime = (
            long_s, profiles, layer, filter_on, st.st_mtime_ns)

    def reload_if_changed(self):
        try:
            m = os.stat(self.path).st_mtime_ns
        except OSError:
            return
        if m == self.mtime:
            return
        self.mtime = m        # évite de répéter le message si le fichier reste invalide
        try:
            self._load()
            print(_("Raccourcis rechargés."), flush=True)
        except Exception as exc:   # fichier invalide : on garde les anciens raccourcis
            print(_("Configuration invalide, anciens raccourcis conservés : {exc}").format(exc=exc),
                  flush=True)


def single_instance_lock():
    """Prend le verrou « une seule copie ». Retourne le fichier ouvert (à garder ouvert tant que
    le script tourne), ou None si une autre copie de hat2_pa.py tourne déjà."""
    os.makedirs(os.path.dirname(LOCK_PATH), exist_ok=True)
    fd = os.open(LOCK_PATH, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)   # NB = ne pas attendre : réponse immédiate
    except BlockingIOError:
        os.close(fd)
        return None
    os.ftruncate(fd, 0)
    os.write(fd, f"{os.getpid()}\n".encode())          # PID noté pour information
    return fd


def rotate_log(path=LOG_PATH, max_bytes=LOG_MAX_BYTES):
    """Garde le journal petit. Le fichier reste le même (il est déjà ouvert « en ajout » par le
    démarrage automatique) : on copie son contenu dans .log.1 puis on le vide."""
    try:
        if os.path.getsize(path) <= max_bytes:
            return
        with open(path, "rb") as src, open(path + ".1", "wb") as dst:
            dst.write(src.read())
        os.truncate(path, 0)
    except OSError:
        pass                   # pas de journal, ou pas le droit : sans importance


def list_hidraw():
    """Retourne [(chemin, vid, pid, nom, phys)] pour chaque node hidraw."""
    res = []
    for node in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            with open(node + "/device/uevent") as f:
                uevent = f.read()
        except OSError:
            continue
        info = dict(l.split("=", 1) for l in uevent.splitlines() if "=" in l)
        m = re.match(r"([0-9A-Fa-f]+):([0-9A-Fa-f]+):([0-9A-Fa-f]+)", info.get("HID_ID", ""))
        if not m:
            continue
        res.append(("/dev/" + os.path.basename(node),
                    int(m.group(2), 16), int(m.group(3), 16),
                    info.get("HID_NAME", ""), info.get("HID_PHYS", "")))
    return res


def find_device():
    cands = [c for c in list_hidraw()
             if c[1] == VENDOR_ID
             and (PRODUCT_ID is None or c[2] == PRODUCT_ID)
             and NAME_HINT.lower() in c[3].lower()
             and PHYS_HINT in c[4]]
    if len(cands) == 1:
        return cands[0][0]
    if not cands:
        return None
    sys.exit(_("Plusieurs nodes hidraw correspondent. Lancez d'abord :  python3 hat2_pa.py --probe\n"
               "puis renseignez PHYS_HINT dans le script, ou utilisez --path :\n")
             + "\n".join(f"  {c[0]}  {c[1]:04x}:{c[2]:04x}  {c[3]}  [{c[4]}]" for c in cands))


def detect_game(profiles):
    """Clé du simulateur lancé (ex. "msfs2024"), ou None. Un processus correspond si son
    programme s'appelle EXACTEMENT comme celui du profil (nom du fichier sans le dossier,
    casse ignorée) : sous Proton, MSFS 2020 = FlightSimulator.exe, MSFS 2024 =
    FlightSimulator2024.exe. Un seul passage dans /proc pour tous les simulateurs."""
    wanted = {p["process"].lower(): key for key, p in profiles.items() if p["process"]}
    found = set()
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                args = f.read().lower().split(b"\0")
        except OSError:
            continue
        for arg in args:
            base = arg.decode("utf-8", "ignore").replace("\\", "/").rsplit("/", 1)[-1]
            if base in wanted:
                found.add(wanted[base])
    for key in profiles:                     # ordre de PROFILES si (par hasard) les deux tournent
        if key in found:
            return key
    return None


def layer_is_on(cfg, data):
    """True si la couche est activée dans la config ET que B9 est maintenu."""
    layer = cfg.layer
    if not layer:
        return False
    bit_set = bool(data[layer["byte"]] & layer["mask"])
    return bit_set == layer["pressed_when_set"]


def fire_xplane(out, action, label, port):
    """X-Plane : envoie la commande en UDP (rien n'est envoyé en mode --dry)."""
    text, command = action
    if out.dry:
        print(f"[dry] {label} -> {text or _('(rien)')}", flush=True)
        return
    if not command:
        return
    try:
        send_xplane(out.sock, port, command)
    except OSError as exc:    # ne doit jamais faire croire que le STICK est perdu
        print(_("Envoi à X-Plane impossible ({exc}).").format(exc=exc), flush=True)


def fire(out, action, label):
    ui = out.ui
    text, codes = action
    if out.dry:
        print(f"[dry] {label} -> {text or _('(rien)')}", flush=True)
        return
    if not codes:
        return
    mods = [c for c in codes if c in MODIFIER_CODES]
    keys = [c for c in codes if c not in MODIFIER_CODES]

    def press(group, value):
        for c in (group if value else reversed(group)):
            ui.write(ecodes.EV_KEY, c, value)
        ui.syn()

    if mods:
        press(mods, 1)                 # 1) modificateurs d'abord
        time.sleep(MOD_DELAY_S)        # 2) le jeu a le temps de les voir
    press(keys, 1)                     # 3) la touche
    time.sleep(HOLD_S)                 # 4) tenue assez longtemps
    press(keys, 0)
    if mods:
        time.sleep(MOD_DELAY_S)
        press(mods, 0)                 # 5) modificateurs relâchés en dernier


class Output:
    """Ce qui sort du script : clavier virtuel (MSFS) et socket UDP (X-Plane).
    En mode --dry, rien n'est créé et les actions sont seulement affichées."""

    def __init__(self, ui, sock, dry):
        self.ui, self.sock, self.dry = ui, sock, dry


def run(path, out, cfg):
    # LECTURE SEULE + non bloquant : on ne touche jamais au stick en écriture.
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    print(_("Lecture de {path}").format(path=path), flush=True)
    state, t0, long_done = 0, 0.0, False
    state_layer, layer_on = False, False
    # quel simulateur est lancé ? (revérifié toutes les 2 s) ; "profile" = None : touches suspendues
    gate = {"profile": "?", "next": 0.0}

    def send(which, layer_used, label):
        key = gate["profile"]
        if key not in cfg.profiles:
            if out.dry:
                print(_("[dry] {label} -> ignoré (aucun simulateur lancé)").format(label=label), flush=True)
            return
        prof = cfg.profiles[key]
        table = prof["acts_layer"] if layer_used else prof["acts"]
        if prof["xplane"]:
            fire_xplane(out, table[state][which], f"{label} [{prof['label']}]", prof["port"])
        else:
            fire(out, table[state][which], f"{label} [{prof['label']}]")

    try:
        while True:
            cfg.reload_if_changed()
            t_now = time.monotonic()
            if t_now >= gate["next"]:
                gate["next"] = t_now + 2.0
                key = detect_game(cfg.profiles)
                if key is None and not cfg.filter_on:
                    key = PROFILES[0][0]          # filtre désactivé : profil par défaut
                if key != gate["profile"]:
                    gate["profile"] = key
                    if key is None:
                        print(_("Aucun simulateur lancé : raccourcis suspendus."), flush=True)
                    else:
                        print(_("{name} détecté : ses raccourcis sont actifs.").format(
                            name=cfg.profiles[key]["label"]), flush=True)
            timeout = 1.0                     # réveil au moins 1x/s pour surveiller le fichier
            if state and not long_done:
                timeout = min(timeout, max(0.0, t0 + cfg.long_s - time.monotonic()))
            r, _w, _x = select.select([fd], [], [], timeout)

            if r:
                try:
                    data = os.read(fd, 256)
                except BlockingIOError:
                    data = b""
                if len(data) == REPORT_SIZE:
                    now_layer = layer_is_on(cfg, data)
                    if now_layer != layer_on:
                        layer_on = now_layer
                        if out.dry:
                            print(f"[dry] B9 : {_('ENFONCÉ') if layer_on else _('relâché')}", flush=True)
                    v = data[HAT_INDEX]
                    if v == 0:
                        if state and not long_done:
                            send(0, state_layer,
                                 f"COURT  dir={state}" + (" +B9" if state_layer else ""))
                        state, long_done = 0, False
                    elif state == 0 and v in DIRECTIONS:
                        # la couche est figée au moment de l'appui sur le HAT
                        state, t0, long_done, state_layer = v, time.monotonic(), False, layer_on
                    # autres valeurs (diagonales...) pendant un appui : ignorées

            if state and not long_done and time.monotonic() - t0 >= cfg.long_s:
                send(1, state_layer,
                     f"LONG   dir={state}" + (" +B9" if state_layer else ""))
                long_done = True
    finally:
        os.close(fd)


def probe():
    """Écoute tous les nodes du stick et dit lequel réagit quand on bouge le HAT 2."""
    nodes = [c for c in list_hidraw()
             if c[1] == VENDOR_ID and (PRODUCT_ID is None or c[2] == PRODUCT_ID)]
    if not nodes:
        sys.exit(_("Aucun node trouvé (vérifiez VENDOR_ID / PRODUCT_ID avec --list)."))
    fds = {}
    for c in nodes:
        try:
            fds[os.open(c[0], os.O_RDONLY | os.O_NONBLOCK)] = c
        except PermissionError:
            sys.exit(_("Accès refusé à {path} : règle udev incorrecte, ou stick pas rebranché "
                       "depuis.").format(path=c[0]))
    last = {}
    print(_("Écoute de {n} nodes. Bougez le HAT 2 (Ctrl+C pour arrêter).").format(n=len(fds)),
          flush=True)
    try:
        while True:
            r, _w, _x = select.select(list(fds), [], [])
            for fd in r:
                try:
                    data = os.read(fd, 256)
                except BlockingIOError:
                    continue
                if len(data) > HAT_INDEX and data[HAT_INDEX] != last.get(fd):
                    last[fd] = data[HAT_INDEX]
                    c = fds[fd]
                    print(f"{c[0]} [{c[4]}] {_('taille')}={len(data)} {_('octet')} {HAT_INDEX} = {data[HAT_INDEX]}",
                          flush=True)
    except KeyboardInterrupt:
        pass


def buttons():
    """Montre quels octets changent quand on appuie sur un bouton du stick (hors HAT 2)."""
    nodes = [c for c in list_hidraw()
             if c[1] == VENDOR_ID and (PRODUCT_ID is None or c[2] == PRODUCT_ID)]
    if not nodes:
        sys.exit(_("Aucun node trouvé (vérifiez VENDOR_ID / PRODUCT_ID avec --list)."))
    fds = {}
    for c in nodes:
        try:
            fds[os.open(c[0], os.O_RDONLY | os.O_NONBLOCK)] = c
        except PermissionError:
            sys.exit(_("Accès refusé à {path}.").format(path=c[0]))
    prev = {}
    print(_("Ne touchez à RIEN (ni axes ni boutons), puis appuyez sur le bouton à identifier,\n"
            "relâchez-le, et recommencez 2 ou 3 fois. Ctrl+C pour arrêter."), flush=True)
    try:
        while True:
            r, _w, _x = select.select(list(fds), [], [])
            for fd in r:
                try:
                    data = os.read(fd, 256)
                except BlockingIOError:
                    continue
                old = prev.get(fd)
                prev[fd] = data
                if old is None or len(old) != len(data):
                    continue
                diffs = [i for i in range(len(data)) if data[i] != old[i]
                         and not (fds[fd][4].endswith("input0") and i == HAT_INDEX)]
                if diffs:
                    c = fds[fd]
                    txt = "  ".join(f"{_('octet')} {i}: {old[i]:08b} -> {data[i]:08b}" for i in diffs[:6])
                    print(f"{c[0]} [{c[4][-6:]}] {txt}", flush=True)
    except KeyboardInterrupt:
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--buttons", action="store_true")
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--path")
    ap.add_argument("--config", default=CONFIG_PATH)
    ap.add_argument("--xp-cmd", metavar="COMMANDE")
    ap.add_argument("--xp-port", type=int, default=None)
    ap.add_argument("--version", action="version", version=f"HAT 2 Flightdeck {APP_VERSION}")
    args = ap.parse_args()

    if args.xp_cmd:          # test : une seule commande envoyée à X-Plane, puis on s'arrête
        try:
            text, command = parse_command(args.xp_cmd)
            port = xplane_port(args.xp_port)
        except ValueError as exc:
            sys.exit(str(exc))
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            send_xplane(sock, port, command)
        print(_("Commande envoyée à X-Plane ({host}, port {port}) : {cmd}").format(
            host=XPLANE_HOST, port=port, cmd=text))
        return

    if args.list:
        for p, vid, pid, name, phys in list_hidraw():
            print(f"{p}  {vid:04x}:{pid:04x}  {name}  [{phys}]")
        return

    if args.probe:
        probe()
        return

    if args.buttons:
        buttons()
        return

    # Une seule copie à la fois (sinon chaque raccourci serait envoyé deux fois).
    # Le mode --dry n'envoie aucune touche : il reste utilisable à côté du script.
    lock = None
    if not args.dry:
        lock = single_instance_lock()
        if lock is None:
            sys.exit(_("hat2_pa.py tourne déjà : cette nouvelle copie s'arrête."))

    if not args.dry:
        rotate_log()
        print(time.strftime("%Y-%m-%d %H:%M:%S ")
              + _("HAT 2 Flightdeck {version} démarré.").format(version=APP_VERSION), flush=True)

    # Arrêt demandé par l'utilitaire (SIGTERM) : on sort proprement, comme avec Ctrl+C,
    # pour que le clavier virtuel soit bien fermé.
    signal.signal(signal.SIGTERM, lambda _sig, _frame: sys.exit(0))

    try:
        cfg = Config(args.config)
    except Exception as exc:
        sys.exit(_("Impossible de lire {path} : {exc}").format(path=args.config, exc=exc))

    ui = None
    sock = None
    if not args.dry:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)   # pour X-Plane (UDP local)
        # On déclare TOUTES les touches dès le départ : ainsi un raccourci ajouté
        # plus tard (en plein vol) fonctionne sans recréer le clavier virtuel.
        try:
            ui = UInput({ecodes.EV_KEY: list(range(1, 249))}, name="HAT2 virtual keyboard")
        except PermissionError:
            sys.exit(_("Accès refusé à /dev/uinput : règle udev (uaccess) manquante ou session non active."))

    try:
        warned = False
        while True:
            path = args.path or find_device()
            if not path:
                if not warned:
                    print(_("Aucun périphérique trouvé (vérifiez VENDOR_ID / PRODUCT_ID avec --list). "
                            "Nouvelle tentative toutes les 2 s..."), flush=True)
                    warned = True
                time.sleep(2)
                continue
            warned = False
            try:
                run(path, Output(ui, sock, args.dry), cfg)
            except PermissionError:
                sys.exit(_("Accès refusé à {path} : règle udev (uaccess) manquante, rebranchez le "
                           "stick.").format(path=path))
            except OSError as exc:  # débranchement, node qui disparaît...
                print(_("Périphérique perdu ({exc}), nouvelle tentative...").format(exc=exc), flush=True)
                time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        if ui:
            ui.close()
        if sock:
            sock.close()


if __name__ == "__main__":
    main()
