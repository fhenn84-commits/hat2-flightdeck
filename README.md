# HAT 2 Flightdeck – raccourcis clavier pour Linux

*English version: [README.en.md](README.en.md)*

Version **0.9.0** (pré-version) – auteur : **iky_tg** – historique : [CHANGELOG.md](CHANGELOG.md) – licence MIT.

Outil Linux qui permet au « chapeau chinois » **HAT 2** du stick
**Turtle Beach VelocityOne Flightdeck** de déclencher des raccourcis clavier,
par exemple pour piloter le pilote automatique de **Microsoft Flight Simulator 2020 et 2024**
(Steam / Proton) et de **X-Plane 12** (version Linux native).

Sous Linux, ce HAT n'est pas vu par la couche joystick classique (evdev/joydev) :
il envoie ses données uniquement sur le flux USB brut (`hidraw`). Cet outil lit ce flux
et le traduit en touches de clavier virtuelles (`uinput`) pour MSFS, ou en **commandes X-Plane**
envoyées en réseau local (UDP) pour X-Plane 12.

> Testé sur Linux Mint 22.3 (Cinnamon, X11), portable Acer Nitro, MSFS 2020 sous
> Proton 9.0 (Beta). Les identifiants USB sont codés pour ce stick (`10f5:7084`).
> Pas testé sur d'autres systèmes ni avec Wayland.

## Fonctions

- **Clics courts et longs** (seuil réglable, 0,4 s par défaut) sur les 4 directions du HAT 2.
- **Couche « B9 maintenu »** : tant que le bouton B9 est maintenu, le HAT 2 utilise un autre jeu
  de raccourcis (8 actions de plus).
- **Un jeu de raccourcis par simulateur** (MSFS 2020, MSFS 2024 et X-Plane 12) : le simulateur
  lancé est détecté tout seul (`FlightSimulator.exe` / `FlightSimulator2024.exe` /
  `X-Plane-x86_64`) ; rien n'est envoyé si aucun simulateur n'est lancé, pour ne pas gêner
  un autre jeu.
- **X-Plane 12 : commandes X-Plane plutôt que touches.** Chaque direction du HAT 2 déclenche une
  commande X-Plane (ex. `sim/autopilot/heading_up`), envoyée en UDP à `127.0.0.1`, port 49000
  (message `CMND`). Aucun conflit avec les raccourcis clavier de X-Plane, fonctionne même si sa
  fenêtre n'a pas le focus. Liste des commandes courantes du pilote automatique dans la fenêtre,
  saisie libre pour les commandes propres à un avion, bouton « Essayer maintenant ».
  Dans X-Plane : *Settings > Network*, « Accept incoming connections » doit être activé.
- **Entrée dans le menu Mint** (catégorie Jeux) et icône correcte dans la liste des fenêtres.
- **Fenêtre de réglage graphique** (GTK 3), trois onglets :
  - *Raccourcis* : on clique sur un bouton puis on appuie sur la combinaison voulue,
    ou on choisit dans une liste (Fin, Début, Page haut/bas, F1 à F24, pavé numérique…)
    pour les touches absentes d'un clavier de portable.
  - *Script* : démarrer / arrêter / redémarrer, lancement automatique à l'ouverture de
    session, option d'icône dans la barre des tâches.
  - *Installation* : installation des composants système en un clic, icône du bureau,
    export / import des réglages, **désinstallation complète** en un clic.
- **Changement des raccourcis en plein vol** : le script relit le fichier de réglages tout seul,
  sans rien redémarrer et sans toucher au stick.
- **Icône dans la zone de notification** tant que le script tourne (clic = ouvrir la fenêtre).

## Principe de sécurité

Une version précédente, lancée en root au démarrage, a fait « disjoncter » le stick. D'où :

- le script tourne **dans la session de l'utilisateur**, jamais en root, jamais au boot ;
- il ouvre le stick en **lecture seule** (`O_RDONLY`), sans `write` ni `grab` ;
- l'accès au stick passe par un **groupe dédié** (`flightstick`) via une règle udev limitée à ce stick ;
- le clavier virtuel `uinput` est le seul périphérique créé : **aucune manette virtuelle**
  (un doublon du stick fait oublier ses réglages à X-Plane) ;
- pour X-Plane, les commandes partent en UDP vers l'ordinateur lui-même (`127.0.0.1`) ;
- **Ctrl+Maj+K** et **Ctrl+Maj+L** déclenchent un avertissement dans la fenêtre : avec la
  programmation actuelle, des boutons de l'écran de la manette des gaz les envoient déjà
  (programmation modifiable avec l'utilitaire Turtle Beach).

## Installation rapide

Prérequis : Linux Mint / Ubuntu avec Python 3 et GTK 3 (installés d'office sur Mint).

```bash
git clone https://github.com/fhenn84-commits/hat2-flightdeck.git ~/HAT2
python3 ~/HAT2/hat2_pa_config.py
```

Puis, dans la fenêtre : onglet **Installation** > **Tout installer / réparer**
(mot de passe demandé une fois). Ensuite : se déconnecter / reconnecter, rebrancher le stick,
et démarrer le script depuis l'onglet **Script**.

Le journal du script (`~/.cache/hat2-pa.log`) est limité : au-delà de 1 Mo, il est déplacé
dans `hat2-pa.log.1`.

### Désinstaller

Onglet **Installation** > **Tout désinstaller…** (mot de passe demandé). Sont retirés : le
lancement automatique, l'icône du bureau, l'entrée du menu, la règle udev
`70-flightdeck-hat2.rules` et le groupe `flightstick` (et, si la case est cochée, vos réglages et
le journal). Sont gardés : le dossier de l'outil (à effacer vous-même), le module `uinput` et les
paquets Python, qui peuvent servir à d'autres programmes. Fermez ensuite votre session et
rouvrez-la.

Procédure détaillée (y compris la méthode manuelle en terminal) :
[`REINSTALLATION_HAT2.txt`](REINSTALLATION_HAT2.txt).

## Fichiers

| Fichier | Rôle |
|---|---|
| `hat2_pa.py` | Le script : lit le HAT 2 (hidraw) et envoie les touches (uinput). |
| `hat2_pa_config.py` | La fenêtre de réglage, le contrôle du script, l'installation, l'icône de la barre des tâches. |
| `hat2_i18n.py` | Les traductions (l'outil s'affiche en français ou en anglais selon la langue du système) et le numéro de version. |
| `CHANGELOG.md` | Historique des versions (français / anglais). |
| `LICENSE` | Licence MIT. |
| `REINSTALLATION_HAT2.txt` | Procédure complète de réinstallation. |
| `CONTEXT.md` | Résumé technique pour reprendre le projet (notamment dans une nouvelle conversation avec Claude). |

Les réglages de l'utilisateur sont dans `~/.config/hat2-pa/mapping.json`
(hors du dépôt), le journal dans `~/.cache/hat2-pa.log`.

## Outils de diagnostic (hat2_pa.py)

```bash
python3 hat2_pa.py --list      # liste les nodes hidraw
python3 hat2_pa.py --probe     # montre quel node réagit au HAT 2
python3 hat2_pa.py --buttons   # trouve où se cache un bouton (ex. B9)
python3 hat2_pa.py --dry       # affiche les actions sans envoyer de touches
python3 hat2_pa.py --xp-cmd sim/autopilot/heading_up   # envoie 1 commande à X-Plane (test)
python3 hat2_pa.py --version   # affiche le numéro de version
```

## Adapter à un autre stick

Les valeurs sont en haut de `hat2_pa.py` : `VENDOR_ID`, `PRODUCT_ID`, `PHYS_HINT`, `REPORT_SIZE`,
`HAT_INDEX` (et, dans `mapping.json`, l'octet et le bit du bouton de couche). Les trois modes
de diagnostic ci-dessus permettent de les retrouver. Dans `hat2_pa_config.py`, adapter aussi
`USB_VENDOR` / `USB_PRODUCT` (règle udev).

Valeurs de ce stick : HAT 2 sur l'interface `input0`, reports de 55 octets, octet 18
(0 = repos, 1 = haut, 5 = bas, 7 = gauche, 3 = droite) ; bouton B9 : octet 21, bit 1.

## État et limites

- Validé en conditions réelles : lecture du HAT 2, clics courts/longs, couche B9, filtre
  « MSFS lancé », fenêtre de réglage, démarrage automatique, icône de la barre des tâches,
  déplacement du dossier.
- Pas encore validé : le bouton « Tout installer / réparer » sur un Linux neuf, l'export /
  l'import des réglages, X-Plane 12 (ajouté, à tester en vol).
- MSFS 2020 n'a pas de commande VNAV assignable à une touche (voir `CONTEXT.md`).

## Licence

[MIT](LICENSE) : chacun peut utiliser, modifier et redistribuer l'outil, à condition de garder
la mention de copyright et la licence. Fourni « tel quel », sans garantie.
