# HAT 2 Flightdeck – keyboard shortcuts for Linux

*Version française : [README.md](README.md)*

Version **0.9.0** (pre-release) – author: **iky_tg** – history: [CHANGELOG.md](CHANGELOG.md) – MIT license.

A Linux tool that lets the **HAT 2** ("Chinese hat") of the
**Turtle Beach VelocityOne Flightdeck** stick trigger keyboard shortcuts, for example to
drive the autopilot of **Microsoft Flight Simulator 2020 and 2024** (Steam / Proton) and of
**X-Plane 12** (native Linux version).

On Linux, this HAT is not seen by the usual joystick layer (evdev/joydev): it only sends its
data on the raw USB stream (`hidraw`). This tool reads that stream and turns it into virtual
keyboard keys (`uinput`) for MSFS, or into **X-Plane commands** sent over the local network
(UDP) for X-Plane 12.

> Tested on Linux Mint 22.3 (Cinnamon, X11), Acer Nitro laptop, MSFS 2020 under
> Proton 9.0 (Beta). The USB IDs are hard-coded for this stick (`10f5:7084`).
> Not tested on other systems or with Wayland.

## Features

- **Short and long presses** (adjustable threshold, 0.4 s by default) on the 4 HAT 2 directions.
- **"B9 held" layer**: while button B9 is held, HAT 2 uses another set of shortcuts
  (8 more actions).
- **One set of shortcuts per simulator** (MSFS 2020, MSFS 2024 and X-Plane 12): the running
  simulator is detected automatically (`FlightSimulator.exe` / `FlightSimulator2024.exe` /
  `X-Plane-x86_64`); nothing is sent when no simulator is running, so other games are not
  disturbed.
- **X-Plane 12: X-Plane commands instead of keys.** Each HAT 2 direction triggers an X-Plane
  command (e.g. `sim/autopilot/heading_up`), sent over UDP to `127.0.0.1`, port 49000
  (`CMND` message). No conflict with X-Plane keyboard shortcuts, works even when its window
  does not have the focus. The window offers a list of common autopilot commands, free typing
  for aircraft-specific commands, and a "Try it now" button.
  In X-Plane: *Settings > Network*, "Accept incoming connections" must be enabled.
- **Entry in the Mint menu** (Games category) and the right icon in the window list.
- **Graphical settings window** (GTK 3), three tabs:
  - *Shortcuts*: click a button, then press the wanted combination, or pick from a list
    (End, Home, Page Up/Down, F1 to F24, keypad…) for keys missing on a laptop keyboard.
  - *Script*: start / stop / restart, automatic start at login, panel icon option.
  - *Installation*: one-click installation of the system components, desktop icon,
    settings export / import, one-click **full uninstall**.
- **Change shortcuts in flight**: the script reloads the settings file by itself, without
  restarting anything and without touching the stick.
- **Icon in the notification area** while the script is running (click = open the window).
- **Single copy**: a second copy of the script stops at once, so no shortcut is ever sent twice.
- **French or English** interface, following the system language
  (force it with `HAT2_LANG=en` or `HAT2_LANG=fr`).

## Safety principle

An earlier version, started as root at boot, made the stick "trip". Hence:

- the script runs **in the user's session**, never as root, never at boot;
- it opens the stick **read-only** (`O_RDONLY`), with no `write` and no `grab`;
- access to the stick goes through a **dedicated group** (`flightstick`) via a udev rule limited
  to this stick;
- the `uinput` virtual keyboard is the only device created: **no virtual joystick**
  (a duplicate of the stick makes X-Plane forget its settings);
- for X-Plane, commands are sent over UDP to the computer itself (`127.0.0.1`);
- **Ctrl+Shift+K** and **Ctrl+Shift+L** trigger a warning in the window: with the current
  programming, throttle screen buttons already send them (the programming can be changed with
  the Turtle Beach utility).

## Quick installation

Requirements: Linux Mint / Ubuntu with Python 3 and GTK 3 (installed by default on Mint).

```bash
git clone https://github.com/fhenn84-commits/hat2-flightdeck.git ~/HAT2
python3 ~/HAT2/hat2_pa_config.py
```

Then, in the window: **Installation** tab > **Install / repair everything**
(password asked once). Then: log out / log back in, replug the stick,
and start the script from the **Script** tab.

The script log (`~/.cache/hat2-pa.log`) is limited: above 1 MB, it is moved to
`hat2-pa.log.1`.

### Uninstall

**Installation** tab > **Uninstall everything…** (password asked). Removed: automatic start,
desktop icon, menu entry, the `70-flightdeck-hat2.rules` udev rule and the `flightstick` group
(and, if the box is ticked, your settings and the log). Kept: the tool folder (delete it
yourself), the `uinput` module and the Python packages, which other programs may use. Then log
out and back in.

Detailed procedure (including the manual terminal method, in French):
[`REINSTALLATION_HAT2.txt`](REINSTALLATION_HAT2.txt).

## Files

| File | Role |
|---|---|
| `hat2_pa.py` | The script: reads HAT 2 (hidraw), sends keys (uinput) or X-Plane commands (UDP). |
| `hat2_pa_config.py` | The settings window, script control, installation, panel icon. |
| `hat2_i18n.py` | Translations (the tool shows in French or English depending on the system language) and the version number. |
| `CHANGELOG.md` | Version history (French / English). |
| `LICENSE` | MIT license. |
| `REINSTALLATION_HAT2.txt` | Full reinstallation procedure (French). |
| `CONTEXT.md` | Technical summary to resume the project (French). |

The user's settings are in `~/.config/hat2-pa/mapping.json` (outside the repository),
the log in `~/.cache/hat2-pa.log`.

## Diagnostic tools (hat2_pa.py)

```bash
python3 hat2_pa.py --list      # list hidraw nodes
python3 hat2_pa.py --probe     # show which node reacts to HAT 2
python3 hat2_pa.py --buttons   # find where a button (e.g. B9) hides in the data
python3 hat2_pa.py --dry       # show the actions without sending anything
python3 hat2_pa.py --xp-cmd sim/autopilot/heading_up   # send 1 command to X-Plane (test)
python3 hat2_pa.py --version   # show the version number
```

## Adapting to another stick

The values are at the top of `hat2_pa.py`: `VENDOR_ID`, `PRODUCT_ID`, `PHYS_HINT`, `REPORT_SIZE`,
`HAT_INDEX` (and, in `mapping.json`, the byte and bit of the layer button). The three
diagnostic modes above help find them. In `hat2_pa_config.py`, also adapt
`USB_VENDOR` / `USB_PRODUCT` (udev rule).

Values for this stick: HAT 2 on interface `input0`, 55-byte reports, byte 18
(0 = rest, 1 = up, 5 = down, 7 = left, 3 = right); button B9: byte 21, bit 1.

## Status and limits

- Validated in real conditions: HAT 2 reading, short/long presses, B9 layer, "simulator
  running" filter, settings window, automatic start, panel icon, folder move, single copy,
  MSFS 2024 detection.
- Not validated yet: the "Install / repair everything" button on a fresh Linux, settings
  export / import, X-Plane 12 (added, to be tested in flight).
- MSFS 2020 has no VNAV command that can be bound to a key (see `CONTEXT.md`).

## License

[MIT](LICENSE): anyone may use, modify and redistribute the tool, provided the copyright notice
and the license are kept. Provided "as is", without warranty.
