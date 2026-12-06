# CONTEXT.md – HAT 2 Flightdeck (à lire en premier pour reprendre le projet)

Ce fichier résume tout ce qu'il faut savoir pour reprendre le projet dans une nouvelle
conversation sans relire l'historique. **À mettre à jour après chaque grosse étape.**

## 1. Objectif

Faire fonctionner le **HAT 2** (chapeau chinois) du stick **Turtle Beach VelocityOne Flightdeck**
sous Linux : le système ne le voit pas, il faut lire le flux USB brut (`hidraw`) et le
transformer en **raccourcis clavier** (clic court / clic long) qui pilotent le pilote
automatique de **MSFS 2020** et **MSFS 2024** (Steam / Proton), et en **commandes X-Plane**
(UDP local) pour **X-Plane 12** (version Linux native), avec un jeu de raccourcis par
simulateur et détection automatique du simulateur lancé.

## 2. Façon de travailler avec l'utilisateur (important)

- Il a **peu de connaissances en code** : s'adresser à lui comme à un débutant.
- Pour les tâches techniques guidées : **une seule étape à la fois**, sans lister toutes
  les étapes d'un coup ; il répond avec des captures d'écran ou le texte du terminal.
- Pour chaque outil à utiliser : dire **où le télécharger et comment l'installer sous Linux**.
- Son crédit d'utilisation est limité : éviter les allers-retours inutiles, regrouper les
  modifications, livrer des fichiers complets prêts à remplacer.
- Réponses en **français**.
- **Règle bilingue (obligatoire) : tout nouvel ajout au projet doit exister en français ET en
  anglais** (outil diffusé sur flightsim.to). Concrètement :
  - chaque nouveau texte affiché (fenêtre, menu, icône, messages du script, fichiers .desktop)
    est entouré de `_()` et sa traduction est ajoutée dans la table `EN` de `hat2_i18n.py`
    (voir §6) ; tester les deux langues (`HAT2_LANG=en` / `HAT2_LANG=fr`) ;
  - toute nouvelle documentation destinée aux utilisateurs (README, notes d'installation…)
    a sa version anglaise ; une doc existante modifiée l'est dans les deux langues.
- Il enregistre son travail avec : `git add .` / `git commit -m "..."` / `git push`.

## 3. Environnement

- Linux Mint 22.3 (Cinnamon, X11), portable Acer Nitro AN515-58, pilote NVIDIA officiel.
- Stick : USB `10f5:7084` ; throttle : USB `10f5:7085`.
- MSFS 2020 via Steam, Proton 9.0 (Beta). Le programme du jeu est `FlightSimulator.exe`.
- MSFS 2024 via Steam (AppID 2537590). Programme du jeu : `FlightSimulator2024.exe`
  (à confirmer chez l'utilisateur avec `pgrep -af FlightSimulator2024`).
- X-Plane 12 via Steam, **version Linux native** (pas de Proton, Steam Linux Runtime 1.0).
  Programme : `X-Plane-x86_64`. Préférences : `~/.steam/steam/steamapps/common/X-Plane 12/Output/preferences`
  (sauvegarde du 06/12/2026 : `/mnt/Commun/sauvegarde-xplane12-preferences-2026-12-06`).
  Stick + manette des gaz Turtle Beach stabilisés dans X-Plane le 06/12 : **ne pas les perturber**.
- MSFS 2020 en Proton 9.0-4, MSFS 2024 en GE-Proton11-16 : **ne pas changer**.
- Dossier d'installation local : `~/Projets/HAT2` (les **trois** fichiers Python ensemble).
- Diffusion prévue sur **flightsim.to** → l'outil est bilingue (voir §6, `hat2_i18n.py`).
- Réglages : `~/.config/hat2-pa/mapping.json` ; journal : `~/.cache/hat2-pa.log`.
- Compte GitHub : **`iky-tg`** (renommé le 06/12/2026, anciennement `fhenn84-commits` ; GitHub
  n'accepte pas le tiret bas), dépôt `hat2-flightdeck`. **Nom d'auteur public : `iky_tg`**
  (son nom sur flightsim.to) : c'est lui qui figure dans la licence, les README et la fenêtre.
- Environnement de Claude (sandbox) : **ni GTK ni python3-evdev** → la fenêtre graphique
  ne peut pas y être lancée. On teste la logique avec des bouchons (faux `gi`, faux `evdev`,
  faux stick via un FIFO `mkfifo`) ; **la fenêtre doit être validée par l'utilisateur**.

## 4. Contraintes cruciales (retour d'expérience)

1. **Jamais de script root/sudo au démarrage** (systemd, règle udev `RUN+=`) : un accès
   exclusif précoce sur le port hidraw a déjà fait disjoncter le stick (blackout) ou l'a rendu
   invisible pour Proton/MSFS. Le noyau doit initialiser le stick normalement.
2. Le script tourne **dans la session graphique de l'utilisateur**, hidraw en **lecture seule**
   non bloquante, sans écriture ni `grab`.
3. Permissions via une règle udev épurée : groupe dédié `flightstick` (voir §8).
4. Les raccourcis doivent pouvoir changer **en plein vol** sans désactiver le stick.
5. **Jamais de manette virtuelle** qui imite le stick (même nom ou même VID/PID `10f5:7084`) :
   ce doublon faisait oublier ses réglages à X-Plane. Le clavier virtuel « HAT2 virtual keyboard »
   ne pose pas de problème.
6. **Ctrl+Maj+K** et **Ctrl+Maj+L** : envoyés par des boutons de l'écran LCD de la manette des gaz
   (partie event24). Ce n'est qu'un exemple : l'écran a beaucoup d'autres touches programmées,
   actuellement pour MSFS 2020, et l'utilitaire Turtle Beach (Windows pour l'instant) permet de
   changer cette programmation et de faire des profils. La fenêtre **avertit** seulement
   (`RESERVED_COMBOS`), sans bloquer.
7. Autres règles udev (ne pas toucher) : `71-flightdeck-stick-souris.rules` cache la partie
   « souris » du stick (mouse3), sans toucher au hidraw du stick.

## 5. Découvertes techniques

- Le HAT 2 n'apparaît que sur hidraw. Le stick expose **deux nodes** (`input0`, `input1`) ;
  le HAT 2 est sur **`input0`** (`PHYS_HINT = "input0"`), identifié avec `--probe`.
- Reports de **55 octets** (pas 64 comme le premier scanneur le laissait croire).
  **Octet 18** : 0 = repos, 1 = haut, 5 = bas, 7 = gauche, 3 = droite (diagonales ignorées).
- Bouton **B9** : même report (`input0`), **octet 21, bit 1** (valeur 1 = enfoncé).
- Règle udev `TAG+="uaccess"` : lue mais l'ACL n'était **pas appliquée** sur les hidraw
  (cause non élucidée) → solution retenue : `GROUP="flightstick", MODE="0660"`.
  (`uaccess` fonctionne pour `/dev/uinput`.)
- **Timing des touches** : MSFS ne lit le clavier qu'une fois par image. Appuyer Ctrl+N en
  30 ms simultanément donnait parfois « N » seul. Solution : modificateurs enfoncés d'abord,
  pause `MOD_DELAY_S = 0.06`, touche tenue `HOLD_S = 0.12`, modificateurs relâchés en dernier.
- Les touches sont enregistrées par **position physique** (code evdev = code GTK − 8 sous X11).
  Sur un clavier AZERTY, la touche marquée A s'appelle « Q » côté evdev ; l'affichage de la
  fenêtre est corrigé via la disposition active (`Gdk.Keymap`), l'envoi reste identique.
- Le clavier du portable n'a pas de touche Fin dédiée (capture « Pavé num. 1 ») → liste de
  touches à choisir (`KEY_CHOICES`) et affichage « PAVÉ NUM. n ».
- `uinput` : toutes les touches (codes 1 à 248) sont déclarées dès le départ pour qu'un
  raccourci ajouté plus tard fonctionne sans recréer le clavier virtuel.
- **MSFS 2020 n'a pas de commande VNAV** assignable (bug connu depuis 2020) ; `Toggle FLC`
  existe. L'utilisateur a renoncé au VNAV.
- Détection du jeu : on compare le **nom exact du programme** (dernier élément du chemin,
  casse ignorée) dans `/proc/*/cmdline`, jamais une simple sous-chaîne (faux positifs avec
  `grep`, `bash -c "…"`). Même principe pour reconnaître le script lui-même.
- **X-Plane 12 : commandes en UDP** plutôt que touches (pas de conflit de raccourcis, marche
  sans focus). Message : `b"CMND\0" + nom_de_commande + b"\0"` vers `127.0.0.1:49000`
  (« Port we receive on »). X-Plane 12 peut refuser le réseau au départ : *Settings > Network*,
  « Accept incoming connections » doit être activé. Liste officielle des commandes :
  `X-Plane 12/Resources/plugins/Commands.txt` (la fenêtre s'en sert pour signaler une faute de
  frappe, sans bloquer : les commandes propres à un avion n'y sont pas).
- Un processus `sh -c 'sleep N && exec python3 …'` (entrée de démarrage automatique en attente)
  est reconnu par sa forme exacte, pour pouvoir être arrêté avant qu'il ne démarre.
- `pkexec` (fenêtre de mot de passe graphique) exécute l'étape système ; code retour 126/127 =
  authentification annulée/refusée.
- Cinnamon : icône de zone de notification via **XApp.StatusIcon** (repli : `Gtk.StatusIcon`) ;
  clic gauche = signal `activate`, clic droit = menu secondaire.
- `gi.require_version("Gdk", "3.0")` obligatoire (sinon Gdk 4 est chargé et plante).
- **Icône dans la liste groupée des fenêtres** : Cinnamon relie une fenêtre à un fichier
  `.desktop` grâce à son WM_CLASS. Lancée par `python3 hat2_pa_config.py`, la fenêtre
  s'appelait « hat2_pa_config.py » → icône générique. Correctif : `GLib.set_prgname` et
  `Gdk.set_program_class` réglés à `APP_ID = "fr.hat2.pa.config"` **avant** l'import de Gtk,
  entrée de menu `~/.local/share/applications/fr.hat2.pa.config.desktop` avec
  `StartupWMClass=fr.hat2.pa.config`, et `Gtk.Window.set_default_icon_name("input-gaming")`.

## 6. Architecture

### `hat2_pa.py` (le script, aucune dépendance GTK)
- Constantes matériel en haut : `VENDOR_ID`, `PRODUCT_ID`, `PHYS_HINT`, `REPORT_SIZE`,
  `HAT_INDEX`, timings, `CONFIG_PATH`.
- `Config` : lit `mapping.json`, **recharge tout seul** si le fichier change (au plus 1 s) ;
  un fichier invalide ou une touche inconnue → on garde les anciens raccourcis.
- `PROFILES` : `(clé, nom, programme)` pour MSFS 2020 et MSFS 2024 (**à garder identique** dans
  les deux fichiers Python).
- `run()` : `select` sur le node hidraw ; machine à états court/long ; `layer_is_on()` lit B9 ;
  la couche est **figée au moment de l'appui** sur le HAT ; `detect_game()` (un seul passage dans
  `/proc`, toutes les 2 s) choisit le profil du simulateur lancé ; `send()` n'envoie rien si aucun
  simulateur n'est lancé (filtre désactivé → profil MSFS 2020 par défaut).
- `fire()` : envoi des touches avec le timing ci-dessus.
- `XPLANE_PROFILES = {"xplane12"}` : ces profils contiennent des **commandes X-Plane**
  (`parse_command`, validées par `XP_CMD_RE`) au lieu de combinaisons de touches ;
  `fire_xplane()` les envoie par `send_xplane()` (socket UDP créé une fois dans `main`) ;
  une erreur d'envoi est seulement affichée (jamais confondue avec un stick perdu).
  `Output` regroupe clavier virtuel, socket et mode `--dry`.
- Journal : `rotate_log()` au démarrage (hors `--dry`) : au-delà de 1 Mo, contenu copié dans
  `hat2-pa.log.1` puis fichier vidé sur place (il reste ouvert « en ajout » par le démarrage
  automatique). Première ligne : « HAT 2 Flightdeck <version> démarré. ».
- Modes : `--list`, `--probe`, `--buttons`, `--dry`, `--path`, `--config`, `--version`,
  `--xp-cmd COMMANDE [--xp-port N]` (envoie une seule commande à X-Plane, pour tester).
- **Une seule copie** (déc. 2026) : `single_instance_lock()` pose un `flock` sur
  `$XDG_RUNTIME_DIR/hat2-pa.lock` (sinon `~/.cache`) ; une 2e copie s'arrête aussitôt avec un
  message. Verrou libéré automatiquement à l'arrêt, même en cas de plantage. Pas de verrou en
  `--dry`. SIGTERM → sortie propre (le clavier virtuel uinput est refermé).

### `hat2_i18n.py` (traductions)
- Langue choisie au lancement : français si `LANGUAGE` / `LC_ALL` / `LC_MESSAGES` / `LANG`
  commence par `fr`, **anglais sinon** ; forçable avec `HAT2_LANG=en` ou `HAT2_LANG=fr`.
- Le texte **français sert de clé** : `_("Texte français")` renvoie la traduction de la table `EN`
  (texte absent = affiché en français). Textes variables : `_("… {name} …").format(name=…)`.
- **Ne jamais utiliser `_` comme variable** (`r, _, _ = …`, `for x, _ in …`) : cela masque la
  fonction de traduction (bug rencontré). Les fichiers .desktop sont bilingues (`Name` + `Name[fr]`).
- Ajouter un texte : l'entourer de `_()` et ajouter sa ligne dans `EN`.
- **`APP_VERSION`** (numéro de version, actuellement `0.9.0`) est aussi dans ce fichier, car les
  deux programmes l'importent. À chaque version publiée : changer `APP_VERSION`, ajouter une
  entrée bilingue dans `CHANGELOG.md`, puis tag Git `vX.Y.Z` et « release » sur GitHub.

### `hat2_pa_config.py` (fenêtre unique, GTK 3)
- Réglages : `default_data` / `load` / `save` (écriture atomique) / `check_settings_file`.
- Onglet **Raccourcis** : un sous-onglet par simulateur (MSFS 2020 / MSFS 2024 / X-Plane 12), chacun
  avec deux tableaux (normal / « B9 maintenu ») et des boutons « Copier ici les raccourcis de … »
  (seulement entre simulateurs du même genre : MSFS ↔ MSFS). Onglet X-Plane : explication, port
  UDP réglable, et `pick_xplane_command` (liste `XP_COMMANDS` des commandes courantes du PA +
  saisie libre + bouton « Essayer maintenant dans X-Plane ») ; affichage par `pretty_action` ; ligne
  « Simulateur lancé » (la fenêtre ouvre seule l'onglet du simulateur détecté) ; capture par
  `key-press-event` (`hardware_keycode - 8`), `pick_from_list`, `key_label` / `pretty` ; cases :
  couche B9, inversion de B9, filtre « simulateur lancé », seuil de clic long (communs aux deux).
- Onglet **Script** : `script_pids`, `start`, `stop` (SIGTERM puis SIGKILL, puis attente
  de la disparition réelle de l'ancienne copie avant « Redémarrer »), démarrage automatique
  (`set_autostart` écrit **deux** fichiers : script + icône), case « Afficher l'icône… ».
- Onglet **Installation** : `ROOT_SCRIPT` exécuté **une seule fois** via `pkexec` (installe
  python3-evdev, python3-gi, gir1.2-gtk-3.0 ; module uinput ; groupe `flightstick` ; règle udev) ;
  puis étape « utilisateur » (démarrage automatique + icône du bureau) ; liste de vérifications
  (`install_checks`) ; export / import des réglages ; **désinstallation** (`on_uninstall` →
  `ROOT_UNINSTALL_SCRIPT` via pkexec : retire la règle 70 et le groupe `flightstick` ; garde
  `uinput.conf`, les paquets et la règle 71 ; puis `remove_user_files` : démarrage automatique,
  icône, entrée du menu, et réglages + journal si la case est cochée) ; version et licence
  affichées en bas de l'onglet et dans le titre de la fenêtre.
  Note : relancer l'utilitaire après une désinstallation recrée l'entrée du menu (réparation
  automatique des chemins) — normal si on veut réinstaller.
- `Tray` (icône) et `HatApp` (`Gtk.Application`, **instance unique** : relancer = ré-afficher la
  fenêtre ; fermer la fenêtre = la cacher ; le programme se ferme seul 20 s après si aucun
  script actif et pas de fenêtre).
- **Réparation automatique des chemins** au lancement (démarrage automatique, icône du bureau et
  entrée du menu ; l'entrée du menu est aussi créée si elle manque).
- `evdev` importé de façon optionnelle (la fenêtre s'ouvre même sans, pour pouvoir l'installer).

## 7. Format de `~/.config/hat2-pa/mapping.json`

```json
{
  "long_press_s": 0.4,
  "layer": {"enabled": false, "byte": 21, "mask": 1, "pressed_when_set": true},
  "game_filter": {"enabled": true},
  "tray_icon": {"enabled": true},
  "profiles": {
    "msfs2020": {"process": "FlightSimulator.exe",
                 "mapping":       {"1": {"short": "ctrl+z", "long": ""}, "5": {...}, ...},
                 "mapping_layer": {"1": {"short": "", "long": ""}, ...}},
    "msfs2024": {"process": "FlightSimulator2024.exe", "mapping": {...}, "mapping_layer": {...}},
    "xplane12": {"process": "X-Plane-x86_64", "udp_port": 49000,
                 "mapping": {"1": {"short": "sim/autopilot/heading_up", "long": ""}, ...},
                 "mapping_layer": {...}}
  }
}
```
Ancien format (avant MSFS 2024 : `mapping` / `mapping_layer` à la racine) : lu automatiquement
comme profil MSFS 2020 par les deux fichiers, puis réécrit au nouveau format à la 1re modification.
Directions : 1 haut, 5 bas, 7 gauche, 3 droite. Combos : `ctrl+shift+z`, `kp1`, `end`, `f5`…
(noms evdev sans `KEY_`, en minuscules). Profil X-Plane : des noms de commandes X-Plane à la
place des combos. Un fichier sans `xplane12` reçoit un profil X-Plane vide. `tray_icon` n'est lu
que par la fenêtre.

## 8. Déploiement (ce que fait l'installation)

- Règle `/etc/udev/rules.d/70-flightdeck-hat2.rules` :
  `KERNEL=="uinput", SUBSYSTEM=="misc", OPTIONS+="static_node=uinput", TAG+="uaccess"` et
  `SUBSYSTEM=="hidraw", ATTRS{idVendor}=="10f5", ATTRS{idProduct}=="7084", GROUP="flightstick", MODE="0660"`.
- `/etc/modules-load.d/uinput.conf`, groupe `flightstick` (l'utilisateur y est ajouté ; reconnexion
  de session + rebranchement du stick nécessaires).
- `~/.config/autostart/hat2-pa.desktop` (script, `sleep 8`) et `hat2-pa-tray.desktop`
  (icône, `sleep 10`, option `--tray`) ; icône du bureau `hat2-config.desktop` ; entrée du menu
  `~/.local/share/applications/fr.hat2.pa.config.desktop` (catégorie Jeux).
- Procédure complète : `REINSTALLATION_HAT2.txt`.

## 9. État actuel

**Validé en conditions réelles (déc. 2026) :** icône dans la liste groupée des fenêtres,
entrée du menu Mint, onglets MSFS 2020 / MSFS 2024, détection automatique de MSFS 2024
(« MSFS 2024 détecté »). **Reste à faire :** choisir et tester en vol les raccourcis du profil
MSFS 2024 (l'utilisateur ne sait pas encore s'ils sont identiques à ceux de 2020) ; vérifier la
version anglaise (`HAT2_LANG=en`) sur la vraie fenêtre ; README en anglais pour flightsim.to.

**Validé auparavant :** lecture du HAT 2 (clics courts/longs),
envoi des touches dans un éditeur et dans MSFS, timing des modificateurs, couche B9,
filtre « MSFS lancé », fenêtre de réglage (raccourcis, liste de touches, affichage AZERTY),
contrôle du script, démarrage automatique, icône de la barre des tâches, déplacement dans
`~/HAT2` avec réparation des chemins.

**Ajouté mais pas encore confirmé :** la case « Afficher l'icône dans la barre des tâches »
(onglet Script) ; le bouton « Tout installer / réparer » ; export / import des réglages ;
une réinstallation complète sur un Linux neuf ; **(déc. 2026)** icône correcte dans la liste
groupée des fenêtres, entrée du menu Mint, profils MSFS 2020 / MSFS 2024 avec détection
automatique (testés ici avec bouchons et faux stick, à valider en vrai).

**Validé le 06/12/2026 :** sécurité « une seule copie » (2e copie refusée à la main, une seule
copie après « Redémarrer », « Démarrer » grisé quand le script tourne). Origine : deux copies vues
en même temps (lancement automatique + utilitaire), ce qui envoyait chaque raccourci deux fois.

**Validé le 06/12/2026 :** profil **X-Plane 12** (détection de `X-Plane-x86_64`, commandes
envoyées en UDP) : `--xp-cmd sim/autopilot/heading_up` et clic court du HAT 2 font bouger le cap
dans X-Plane. Réglages réseau de X-Plane : « Accepter les connexions entrantes » activé (en bas de
Paramètres > Réseau) ; port 49000 = « Port de réception (hérité) » (le « Port sur lequel nous
recevons » est 49010) : garder 49000. Ajouté aussi : avertissement (sans blocage) pour
Ctrl+Maj+K / L, README anglais (`README.en.md`).

**Ajouté le 06/12/2026 (testé ici avec bouchons, à valider en vrai) :** licence MIT (`LICENSE`),
version 0.9.0 (`APP_VERSION`, `--version`, titre de la fenêtre, `CHANGELOG.md`), journal limité,
bouton « Tout désinstaller… ».

## 10. Reste à faire / idées

- Confirmer les points ci-dessus.
- Prévu plus tard (décidé le 06/12) : bouton « Copier un rapport pour le support » ; test du
  HAT 2 en direct dans la fenêtre. Écarté : exemples de réglages tout prêts (chacun a ses
  envies) ; réglage du temps d'appui pour PC lents (inutile).
- À étudier : profils par avion dans X-Plane (tester avec le Zibo 737) ; diagonales du HAT 2
  (risque de confusion haut / diagonale) ; FlightGear (prochaine version) ; autres
  distributions et Wayland.
- Idée de l'utilisateur : un **utilitaire Linux pour programmer l'écran LCD de la manette des gaz**
  (profils par simulateur), à la place de l'utilitaire Windows de Turtle Beach. Projet séparé.
- **X-Plane 12** : confirmer que le stick et la manette des gaz gardent leurs réglages après
  plusieurs lancements ; choisir les commandes de l'utilisateur (couche B9 comprise).
- Autres idées possibles : couches avec d'autres boutons ; support d'un autre stick (valeurs
  matérielles en dur).

## 11. Reprendre dans une nouvelle conversation

1. Donner à Claude le lien brut de ce fichier :
   `https://raw.githubusercontent.com/iky-tg/hat2-flightdeck/main/CONTEXT.md`
   (ou coller son contenu).
2. Si une modification du code est demandée, coller le fichier concerné (`hat2_pa.py` ou
   `hat2_pa_config.py`) : Claude renverra des fichiers complets prêts à remplacer dans `~/Projets/HAT2`.
3. Après la modification : tester, puis `git add .` / `git commit -m "…"` / `git push`, et mettre à
   jour ce fichier si l'état a changé.
