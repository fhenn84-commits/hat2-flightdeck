#!/usr/bin/env python3
"""
HAT 2 (Turtle Beach VelocityOne Flightdeck) -> raccourcis clavier (uinput).

- Tourne en espace utilisateur (session Cinnamon), jamais en root.
- hidraw ouvert en LECTURE SEULE, non bloquante : aucun write, aucun grab.
- Clavier virtuel uinput : seul ce périphérique est créé, le stick reste intact.
- Les touches ne sont envoyées que si MSFS 2020 est lancé (processus FlightSimulator.exe),
  donc aucune interférence avec un autre jeu (réglable dans mapping.json : game_filter).
- Couche optionnelle : tant que le bouton B9 est maintenu, le HAT 2 utilise un autre
  jeu de raccourcis (réglé dans l'utilitaire, onglet « B9 maintenu »).
- Les raccourcis sont lus dans ~/.config/hat2-pa/mapping.json (édité avec
  hat2_pa_config.py) et RECHARGÉS AUTOMATIQUEMENT quand le fichier change :
  on peut modifier les touches en plein vol, sans rien redémarrer.

Usage :
  python3 hat2_pa.py --list            # liste les nodes hidraw
  python3 hat2_pa.py --probe           # montre quel node réagit au HAT 2
  python3 hat2_pa.py --buttons         # trouve où se cache un bouton (ex. B9) dans les données
  python3 hat2_pa.py --dry             # affiche les actions sans envoyer de touches
  python3 hat2_pa.py                   # mode normal
  python3 hat2_pa.py --path /dev/hidraw7
"""
import argparse
import glob
import json
import os
import re
import select
import sys
import time

from evdev import UInput, ecodes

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
            raise ValueError(f"Touche inconnue dans '{text}' : {part}")
        codes.append(ecodes.ecodes[name])
    return (text, codes)


def default_config():
    empty = {str(d): {"short": "", "long": ""} for d in DIRECTIONS}
    return {"long_press_s": DEFAULT_LONG_PRESS_S,
            # B9 : octet 21, bit 1 du report (trouvé avec --buttons)
            "layer": {"enabled": False, "byte": 21, "mask": 1, "pressed_when_set": True},
            "game_filter": {"enabled": True, "process": "FlightSimulator.exe"},
            "mapping": json.loads(json.dumps(empty)),
            "mapping_layer": json.loads(json.dumps(empty))}


class Config:
    """Lit mapping.json et le relit tout seul dès que le fichier change."""

    def __init__(self, path):
        self.path = path
        self.mtime = None
        self.long_s = DEFAULT_LONG_PRESS_S
        self.acts = {d: [("", None), ("", None)] for d in DIRECTIONS}
        self.acts_layer = {d: [("", None), ("", None)] for d in DIRECTIONS}
        self.layer = None     # None = couche désactivée
        self.game = "FlightSimulator.exe"   # None = envoyer les touches quoi qu'il arrive
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(default_config(), f, indent=2)
            print(f"Fichier de configuration créé : {path}", flush=True)
        self._load()          # au démarrage, une erreur est fatale (message clair)

    def _load(self):
        st = os.stat(self.path)
        with open(self.path, encoding="utf-8") as f:
            data = json.load(f)
        long_s = float(data.get("long_press_s", DEFAULT_LONG_PRESS_S))
        if not 0.1 <= long_s <= 3.0:
            raise ValueError("long_press_s doit être entre 0.1 et 3.0")
        def build(mapping):
            res = {}
            for d in DIRECTIONS:
                entry = (mapping or {}).get(str(d), {})
                res[d] = [parse_combo(entry.get("short")), parse_combo(entry.get("long"))]
            return res

        acts = build(data.get("mapping"))
        acts_layer = build(data.get("mapping_layer"))
        layer = None
        raw = data.get("layer") or {}
        if raw.get("enabled"):
            byte, mask = int(raw.get("byte", 21)), int(raw.get("mask", 1))
            if not 0 <= byte < REPORT_SIZE:
                raise ValueError(f"layer.byte doit être entre 0 et {REPORT_SIZE - 1}")
            if not 1 <= mask <= 255:
                raise ValueError("layer.mask doit être entre 1 et 255")
            layer = {"byte": byte, "mask": mask,
                     "pressed_when_set": bool(raw.get("pressed_when_set", True))}
        gf = data.get("game_filter") or {}
        game = None
        if gf.get("enabled", True):
            game = str(gf.get("process", "FlightSimulator.exe")).strip() or None
        # tout est valide : on applique d'un seul coup
        self.long_s, self.acts, self.acts_layer, self.layer, self.game, self.mtime = (
            long_s, acts, acts_layer, layer, game, st.st_mtime_ns)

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
            print("Raccourcis rechargés.", flush=True)
        except Exception as exc:   # fichier invalide : on garde les anciens raccourcis
            print(f"Configuration invalide, anciens raccourcis conservés : {exc}", flush=True)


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
    sys.exit("Plusieurs nodes hidraw correspondent. Lancez d'abord :  python3 hat2_pa.py --probe\n"
             "puis renseignez PHYS_HINT dans le script, ou utilisez --path :\n"
             + "\n".join(f"  {c[0]}  {c[1]:04x}:{c[2]:04x}  {c[3]}  [{c[4]}]" for c in cands))


def game_running(name):
    """True si un processus a pour programme exactement `name` (comparaison sur le nom du
    fichier, sans le dossier). Sous Proton, MSFS 2020 apparaît comme FlightSimulator.exe."""
    needle = name.lower()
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
            if base == needle:
                return True
    return False


def layer_is_on(cfg, data):
    """True si la couche est activée dans la config ET que B9 est maintenu."""
    layer = cfg.layer
    if not layer:
        return False
    bit_set = bool(data[layer["byte"]] & layer["mask"])
    return bit_set == layer["pressed_when_set"]


def fire(ui, action, label):
    text, codes = action
    if ui is None:
        print(f"[dry] {label} -> {text or '(rien)'}", flush=True)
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


def run(path, ui, cfg):
    # LECTURE SEULE + non bloquant : on ne touche jamais au stick en écriture.
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    print(f"Lecture de {path}", flush=True)
    state, t0, long_done = 0, 0.0, False
    state_layer, layer_on = False, False
    gate = {"ok": None, "next": 0.0}      # le jeu est-il lancé ? (revérifié toutes les 2 s)

    def send(action, label):
        if not gate["ok"]:
            if ui is None:
                print(f"[dry] {label} -> ignoré (MSFS non lancé)", flush=True)
            return
        fire(ui, action, label)

    try:
        while True:
            cfg.reload_if_changed()
            t_now = time.monotonic()
            if t_now >= gate["next"]:
                gate["next"] = t_now + 2.0
                ok = cfg.game is None or game_running(cfg.game)
                if ok != gate["ok"]:
                    gate["ok"] = ok
                    print("Jeu détecté : raccourcis actifs." if ok
                          else "Jeu non lancé : raccourcis suspendus.", flush=True)           # ne touche qu'au fichier de config
            timeout = 1.0                     # réveil au moins 1x/s pour surveiller le fichier
            if state and not long_done:
                timeout = min(timeout, max(0.0, t0 + cfg.long_s - time.monotonic()))
            r, _, _ = select.select([fd], [], [], timeout)

            if r:
                try:
                    data = os.read(fd, 256)
                except BlockingIOError:
                    data = b""
                if len(data) == REPORT_SIZE:
                    now_layer = layer_is_on(cfg, data)
                    if now_layer != layer_on:
                        layer_on = now_layer
                        if ui is None:
                            print(f"[dry] B9 : {'ENFONCÉ' if layer_on else 'relâché'}", flush=True)
                    v = data[HAT_INDEX]
                    if v == 0:
                        if state and not long_done:
                            table = cfg.acts_layer if state_layer else cfg.acts
                            send(table[state][0],
                                 f"COURT  dir={state}" + (" +B9" if state_layer else ""))
                        state, long_done = 0, False
                    elif state == 0 and v in cfg.acts:
                        # la couche est figée au moment de l'appui sur le HAT
                        state, t0, long_done, state_layer = v, time.monotonic(), False, layer_on
                    # autres valeurs (diagonales...) pendant un appui : ignorées

            if state and not long_done and time.monotonic() - t0 >= cfg.long_s:
                table = cfg.acts_layer if state_layer else cfg.acts
                send(table[state][1],
                     f"LONG   dir={state}" + (" +B9" if state_layer else ""))
                long_done = True
    finally:
        os.close(fd)


def probe():
    """Écoute tous les nodes du stick et dit lequel réagit quand on bouge le HAT 2."""
    nodes = [c for c in list_hidraw()
             if c[1] == VENDOR_ID and (PRODUCT_ID is None or c[2] == PRODUCT_ID)]
    if not nodes:
        sys.exit("Aucun node trouvé (vérifiez VENDOR_ID / PRODUCT_ID avec --list).")
    fds = {}
    for c in nodes:
        try:
            fds[os.open(c[0], os.O_RDONLY | os.O_NONBLOCK)] = c
        except PermissionError:
            sys.exit(f"Accès refusé à {c[0]} : règle udev incorrecte, ou stick pas rebranché depuis.")
    last = {}
    print(f"Écoute de {len(fds)} nodes. Bougez le HAT 2 (Ctrl+C pour arrêter).", flush=True)
    try:
        while True:
            r, _, _ = select.select(list(fds), [], [])
            for fd in r:
                try:
                    data = os.read(fd, 256)
                except BlockingIOError:
                    continue
                if len(data) > HAT_INDEX and data[HAT_INDEX] != last.get(fd):
                    last[fd] = data[HAT_INDEX]
                    c = fds[fd]
                    print(f"{c[0]} [{c[4]}] taille={len(data)} octet {HAT_INDEX} = {data[HAT_INDEX]}",
                          flush=True)
    except KeyboardInterrupt:
        pass


def buttons():
    """Montre quels octets changent quand on appuie sur un bouton du stick (hors HAT 2)."""
    nodes = [c for c in list_hidraw()
             if c[1] == VENDOR_ID and (PRODUCT_ID is None or c[2] == PRODUCT_ID)]
    if not nodes:
        sys.exit("Aucun node trouvé (vérifiez VENDOR_ID / PRODUCT_ID avec --list).")
    fds = {}
    for c in nodes:
        try:
            fds[os.open(c[0], os.O_RDONLY | os.O_NONBLOCK)] = c
        except PermissionError:
            sys.exit(f"Accès refusé à {c[0]}.")
    prev = {}
    print("Ne touchez à RIEN (ni axes ni boutons), puis appuyez sur le bouton à identifier,\n"
          "relâchez-le, et recommencez 2 ou 3 fois. Ctrl+C pour arrêter.", flush=True)
    try:
        while True:
            r, _, _ = select.select(list(fds), [], [])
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
                    txt = "  ".join(f"octet {i}: {old[i]:08b} -> {data[i]:08b}" for i in diffs[:6])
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
    args = ap.parse_args()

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

    try:
        cfg = Config(args.config)
    except Exception as exc:
        sys.exit(f"Impossible de lire {args.config} : {exc}")

    ui = None
    if not args.dry:
        # On déclare TOUTES les touches dès le départ : ainsi un raccourci ajouté
        # plus tard (en plein vol) fonctionne sans recréer le clavier virtuel.
        try:
            ui = UInput({ecodes.EV_KEY: list(range(1, 249))}, name="HAT2 virtual keyboard")
        except PermissionError:
            sys.exit("Accès refusé à /dev/uinput : règle udev (uaccess) manquante ou session non active.")

    try:
        warned = False
        while True:
            path = args.path or find_device()
            if not path:
                if not warned:
                    print("Aucun périphérique trouvé (vérifiez VENDOR_ID / PRODUCT_ID avec --list). "
                          "Nouvelle tentative toutes les 2 s...", flush=True)
                    warned = True
                time.sleep(2)
                continue
            warned = False
            try:
                run(path, ui, cfg)
            except PermissionError:
                sys.exit(f"Accès refusé à {path} : règle udev (uaccess) manquante, rebranchez le stick.")
            except OSError as exc:  # débranchement, node qui disparaît...
                print(f"Périphérique perdu ({exc}), nouvelle tentative...", flush=True)
                time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        if ui:
            ui.close()


if __name__ == "__main__":
    main()
