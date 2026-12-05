# AquaStrap Version Vet

AquaStrap is a modular Python/Tkinter desktop application for Linux users of the Sober Roblox client. It opens on a launcher card with Launch Roblox, Configure settings, and Launch Roblox Studio actions, then hands off to a settings window with real tabs and toggles for common Sober options. It edits Sober's JSON configuration and offers a searchable FastFlag editor with validation, presets, manual add/delete, and automatic timestamped backups.

The interface is painted directly on Tk canvases: rounded panels and cards, animated hover states, sliding page transitions, and a procedurally drawn moonlit ocean backdrop.

The in-game overlay (F8) is a PS5-style control centre: a shelf of recently played experiences with their real cover art, the running game first as a live "Now playing" tile, and a player strip underneath. Picking a tile joins that experience through Sober's `roblox://` handler; the tiles, player strip and settings sheet float on glass cards whose rounded corners come from real X11 window shaping, with antialiased gradient faces, a hint of film grain, and spring-driven motion for the entrance, tile focus, settings sheet and toggles.

## UI patterns used

The design follows patterns found in Bloxstrap, Fishstrap, and Voidstrap: grouped settings instead of one long form, clear navigation tabs, settings cards with explicit toggles, a searchable advanced FastFlag editor, warnings for risky values, and presets for common hardware profiles. Windows-specific launcher behavior was not copied; these patterns were adapted to Sober's Linux JSON configuration.

## Features

- Start screen launcher with animated ocean backdrop and rounded action cards.
- Functional settings pages with animated toggle switches, grouped into General, Graphics, Display, and Integrations.
- Rounded floating panels, hover animations, and slide-in page transitions.
- Searchable FastFlag catalog based on flags documented as allowlisted for Sober.
- Add, edit, delete selected, delete all, and manual JSON-valued FastFlags.
- Client selector for Sober and Mocktail. Sober uses its nested `fflags` configuration; Mocktail uses `~/.config/mocktail/fflags.json` with direct flag keys.
- Low-End/Stability, Balanced, and Maximum Graphics presets.
- Atomic JSON writes to `~/.var/app/org.vinegarhq.Sober/config/sober/config.json`; only the nested `fflags` object is replaced, so every other property is left as it was.
- Automatic backup before overwriting an existing configuration.
- In-game font changer that installs .ttf, .otf, or .ttc fonts through Sober's asset overlay, leaving the APK and system fonts untouched.
- Optional Discord Rich Presence (Application ID only, no bot token) that shows the active AquaStrap page.
- Bundled supplied application icon.
- Modular, object-oriented Python with no placeholder comments.

## Dependencies and setup

Install Python 3.10 or newer and Tkinter. On Debian/Ubuntu:

```bash
sudo apt install python3 python3-tk
```

Pillow is listed in `requirements.txt` as an optional dependency. The application uses Tkinter's built-in PNG support and runs without Pillow; when Pillow is installed, the overlay renders its glass surfaces and antialiased tile faces with it, and otherwise falls back to flat canvas gradients.

## Discord Rich Presence

Rich Presence is preconfigured with AquaStrap's own Discord application, so it starts with the app. No bot account, token, or invite is needed - presence is published through the Discord desktop app over its local IPC socket.

The Application ID is private: it does not appear anywhere in the interface and is never written to the settings file. Nothing needs to be configured.

Just keep the Discord desktop app running. The presence shows `AquaStrap` with the current page, and the `logo` art asset is already uploaded to the AquaStrap Discord application.

These preferences are stored in `~/.config/aquastrap/settings.json` and are separate from Sober's own `discord_rpc_enabled` setting, which controls the in-game presence published by Sober itself.

## Install from the ZIP

Extract the ZIP, open a terminal in the extracted folder, and run:

```bash
chmod +x installer.sh
./installer.sh
```

The installer copies the application to `~/.local/share/aquastrap`, creates the command `~/.local/bin/aquastrap`, and adds a desktop-menu entry at `~/.local/share/applications/aquastrap.desktop`. It checks for Python 3 and Tkinter but does not silently install system packages or require root access.

Launch:

```bash
cd /home/ubuntu/aquastrap
python3 app.py
```

Close Sober before saving. If the JSON file already exists, a backup named `config.backup-YYYYMMDD-HHMMSS.json` is created beside it before replacement.

## Project structure

- `app.py`: application entry point and icon setup.
- `launch.py`: start screen with launch actions and links.
- `ui.py`: settings window, sidebar navigation, pages, dialogs, toggles, search, presets, and CRUD actions.
- `theme.py`: palette, rounded-shape helpers, animation helper, and the ocean backdrop.
- `discord_rpc.py`: dependency-free Discord Rich Presence client over local IPC.
- `app_config.py`: AquaStrap's own preferences (Discord presence settings).
- `models.py`: typed configuration and FastFlag validation models.
- `catalog.py`: Sober setting metadata and allowlisted FastFlag definitions.
- `presets.py`: curated performance presets.
- `config_store.py`: JSON load/save, atomic writes, and backups.
- `images/AquaStrap/`: AquaStrap artwork - `AquaStrap.png` (window and desktop icon), `AquaStrap-Logo.png` (in-app logo), and `AquaStrap-Discord.png` (full-bleed 1024x1024 Rich Presence art).
- `images/AquaStrap/assets/`: sidebar and launcher icons, with muted and active variants.

## Community

- Discord: https://discord.gg/ECsQ7xa3Xd
- GitHub: https://github.com/redluasacc/AquaStrap (also `GITHUB_URL` in `theme.py`; an empty value falls back to a "link coming soon" note).

The application is **AquaStrap Version Vet**: the window titles, the About card and the installer read `APP_TITLE` from `theme.py`, while the launcher and sidebar show `AquaStrap` with a `Version Vet` line underneath.

## Sources

- Official Sober configuration: https://vinegarhq.org/Sober/Configuration/index.html
- Sober FastFlags allowlist and presets: https://github.com/dyokism/sober-fastflags
- Bloxstrap FastFlags guidance: https://github.com/bloxstraplabs/bloxstrap/wiki/A-guide-to-FastFlags/1ce61b0fb908dfab16a4c18105d47060f71d52a2
- Voidstrap project reference: https://github.com/KloBraticc/Voidstrap
