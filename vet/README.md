# AquaStrap Version Vet

AquaStraps is a modular Python/Tkinter desktop application for Linux users of the Sober Roblox client. It opens on a launcher card with Launch Roblox, Configure settings, and Launch Roblox Studio actions, then hands off to a settings window with real tabs and toggles for common Sober options. It edits Sober's commented JSON configuration and offers a searchable FastFlag editor with validation, presets, manual add/delete, and automatic timestamped backups.

The interface is painted directly on Tk canvases: rounded panels and cards, animated hover states, sliding page transitions, and a procedurally drawn moonlit ocean backdrop.

The in-game **Dock** (F8) is a console-style control centre: a full-width bar pinned to the Sober window, with a shelf of recently played experiences and their real cover art, the running game first as a larger, white-ringed "Now Playing" tile. The bottom strip carries the signed-in player, the running game and session, a live Robux balance, eight quick toggles, a **Copy Link** button and a close button. Opening the Dock drops a click-through scrim over the Sober window only, not the whole desktop; it lets every key through to the game and fades away when the Dock closes. Picking a tile joins that experience through Sober's `roblox://` handler. Tiles are cut out of the Dock window with real X11 shaping so the dimmed game shows between them, and the settings sheet floats above on a glass card with antialiased gradient faces, a hint of film grain, and spring-driven motion for the entrance, tile focus, settings sheet and toggles. The Dock follows the Sober window when it is moved or resized. Closing AquaStrap's window leaves a hidden instance running, so F8 keeps summoning the Dock over Sober; launching AquaStrap again raises that same window instead of starting a duplicate.

## UI patterns used

The design follows patterns found in Bloxstrap, Fishstrap, and Voidstrap: grouped settings instead of one long form, clear navigation tabs, settings cards with explicit toggles, a searchable advanced FastFlag editor, warnings for risky values, and presets for common hardware profiles. Windows-specific launcher behavior was not copied; these patterns were adapted to Sober's Linux JSON configuration.

## Features

- Start screen launcher with animated ocean backdrop and rounded action cards.
- Closing the window keeps AquaStrap alive in the background: the F8 Dock, its hotkeys and Dock music keep working over Sober, and a second launch raises the existing window. Once the Sober session the hidden instance was serving closes, that instance exits on its own; `aquastrap --quit` still ends it immediately.
- Functional settings pages with animated toggle switches, grouped into General, Graphics, Display, and Integrations, plus a Mods page for font and skybox replacements.
- Rounded floating panels, hover animations, and slide-in page transitions.
- Searchable FastFlag catalog based on flags documented as allowlisted for Sober.
- Add, edit, delete selected, delete all, and manual JSON-valued FastFlags.
- Client selector for Sober and Mocktail. Sober uses its nested `fflags` configuration; Mocktail uses `~/.config/mocktail/fflags.json` with direct flag keys.
- Low-End/Stability, Balanced, and Maximum Graphics presets.
- Atomic JSONC writes to `~/.var/app/org.vinegarhq.Sober/config/sober/config.json`; Sober's leading comment header and every property outside the nested `fflags` object are preserved.
- Automatic backup before overwriting an existing configuration.
- GameBanana Mod Browser for Roblox: search, sort by popular/newest, paginate, view thumbnails and authors, and install mods without leaving AquaStrap.
- Safe mod downloads: 512 MB archive limit, 2 GB extracted limit, path traversal and symlink rejection, and archives containing `.exe`, `.dll`, `.so`, or `.sh` files are rejected before extraction.
- Local mod library under `~/.local/share/aquastrap/mods/<mod_id>/` with per-mod `metadata.json` for name, enabled state, priority, author, and FastFlags. Windows `PlatformContent/pc` layouts are normalized for Sober's Android asset overlay.
- Pre-launch mod staging: AquaStrap rebuilds `asset_overlay` from enabled mods in priority order, preserves the existing font/skybox overlays, and merges mod FastFlags into Sober's commented `config.json` (or `Config.json`) under `fflags` without replacing the rest of the user's configuration. Staging runs before both native and Flatpak Sober launches.
- Mods tab with an in-game font changer that installs .ttf, .otf, or .ttc fonts through Sober's asset overlay, leaving the APK and system fonts untouched.
- Bundled WAV cues when the F8 dock opens and closes, played through PipeWire, PulseAudio, ALSA, FFmpeg, or Canberra without adding a Python dependency; playback is skipped when no audio CLI is available.
- Skybox changer that installs a six-face cubemap through the same overlay. PNG, JPEG, WebP, and DDS faces are resized to 512x512 and encoded to Sober's KTX texture format with opaque DXT3; existing ETC1, DXT3, or DXT5 KTX/.tex faces are copied unchanged. One button restores the default sky.
- F8 Dock identifies the signed-in player from the Sober session and remembers their profile, so the avatar and display name appear even when no experience is running.
- Dock shows the signed-in player's Robux balance using Sober's local login cookie and copies the current game's public Roblox link from the Copy Link button. The cookie is sent only to Roblox's currency endpoint and is never stored by AquaStrap.
- Dock music player for local audio under `~/Music`, with previous/play-pause/next controls, an Open File picker, and automatic next-track playback. It uses `ffplay` or `mpv` when available and falls back to `pw-play`, `paplay`, or `aplay`; music keeps playing when the Dock is closed. Use `OPEN FILE` to import a track outside the Music folder; it is saved into `~/Music` and then played.
- Optional Discord Rich Presence (Application ID only, no bot token) that shows the active AquaStrap page.
- Bundled supplied application icon.
- Modular, object-oriented Python with no placeholder comments.

## Dependencies and setup

Install Python 3.10 or newer and Tkinter. On Debian/Ubuntu:

```bash
sudo apt install python3 python3-tk
```

Pillow is listed in `requirements.txt` as an optional dependency. The application uses Tkinter's built-in PNG support and runs without Pillow; when Pillow is installed, the overlay renders its glass surfaces and antialiased tile faces with it, and otherwise falls back to flat canvas gradients. The GameBanana browser uses Pillow for JPEG thumbnails; without it, mod rows show a placeholder instead.

Run the tests with:

```bash
python3 -m unittest discover -s tests -v
```

## Discord Rich Presence

Rich Presence is preconfigured with AquaStrap's own Discord application, so it starts with the app. No bot account, token, or invite is needed - presence is published through the Discord desktop app over its local IPC socket.

The Application ID is private: it does not appear anywhere in the interface and is never written to the settings file. Nothing needs to be configured.

Just keep the Discord desktop app running. The presence shows `AquaStrap` with the current page, and the `logo` art asset is already uploaded to the AquaStrap Discord application. To use a different uploaded asset name, set `discord_image_key` in `~/.config/aquastrap/settings.json`.

These preferences are stored in `~/.config/aquastrap/settings.json` and are separate from Sober's own `discord_rpc_enabled` setting, which controls the in-game presence published by Sober itself.

## Install from the ZIP

Extract the ZIP, open a terminal in the extracted folder, and run:

```bash
chmod +x installer.sh
./installer.sh
```

The installer copies the application to `~/.local/share/aquastrap`, creates the command `~/.local/bin/aquastrap`, and adds a desktop-menu entry at `~/.local/share/applications/aquastrap.desktop`. It checks for Python 3 and Tkinter but does not silently install system packages or require root access.

Uninstall:

```bash
./installer.sh --uninstall
```

That removes `~/.local/share/aquastrap`, the `aquastrap` command and the desktop entry, and leaves your settings in place. Add `--purge` to also delete AquaStrap's own data in `~/.config/aquastrap` (preferences and recently played list) and `~/.cache/aquastrap` (cached cover art). Sober's configuration and the backups beside it are never touched.

Launch:

```bash
cd /home/ubuntu/aquastrap
python3 app.py
```

Closing the window (or pressing Escape on the launcher) hides AquaStrap rather than quitting, because the F8 Dock needs the process alive. Run the same command again to raise the hidden window; `aquastrap --quit` (or the launcher's Quit button) ends the process for good. A hidden instance that was serving a Sober session stops itself a couple of seconds after Sober closes, so no background copy is left behind.

Close Sober before saving. If the JSON file already exists, a backup named `config.backup-YYYYMMDD-HHMMSS.json` is created beside it before replacement.

## Project structure

- `app.py`: application entry point and icon setup.
- `instance.py`: single-instance handoff over a Unix socket, so a closed window keeps running and a second launch raises it.
- `launch.py`: start screen with launch actions and links.
- `ui.py`: settings window, sidebar navigation, pages, dialogs, search, presets, and CRUD actions.
- `ui_widgets.py`: shared rounded cards, animated buttons, and toggle switches.
- `mod_browser.py`: the GameBanana browser window, thumbnail loading, install flow, and installed-mod controls.
- `theme.py`: palette, rounded-shape helpers, animation helper, and the ocean backdrop.
- `discord_rpc.py`: dependency-free Discord Rich Presence client over local IPC.
- `app_config.py`: AquaStrap's own preferences (Discord presence settings).
- `models.py`: typed configuration and FastFlag validation models.
- `catalog.py`: Sober setting metadata and allowlisted FastFlag definitions.
- `presets.py`: curated performance presets.
- `config_store.py`: JSON load/save, atomic writes, and backups.
- `sober_fonts.py`: installs a custom in-game font through Sober's asset overlay.
- `sober_skybox.py`: installs or removes a six-face skybox through Sober's asset overlay.
- `music.py`: local playlist discovery and subprocess playback for the Dock music panel; no Python audio dependency.
- `gamebanana.py`: GameBanana API browsing, download limits, archive inspection, executable rejection, and safe extraction.
- `mod_manager.py`: local mod library, Windows-to-Android normalization, priority handling, asset staging, and FastFlag merging.
- `tests/`: unit tests for normalization, archive rejection, staging, and config merging.
- `images/AquaStrap/`: AquaStrap artwork - `AquaStrap.png` (window and desktop icon), `AquaStrap-Logo.png` (in-app logo), and `AquaStrap-Discord.png` (full-bleed 1024x1024 Rich Presence art).
- `images/AquaStrap/assets/`: sidebar and launcher icons, with muted and active variants.
- `sounds/`: bundled dock open and close cues (`DockOpen.wav`, `DockClose.wav`).

## Community

- Discord: https://discord.gg/ECsQ7xa3Xd
- GitHub: https://github.com/redluasacc/AquaStrap (also `GITHUB_URL` in `theme.py`; an empty value falls back to a "link coming soon" note).

The application is **AquaStrap Version Vet**: the window titles, the About card and the installer read `APP_TITLE` from `theme.py`, while the launcher and sidebar show `AquaStrap` with a `Version Vet` line underneath.

## Sources

- Official Sober configuration: https://vinegarhq.org/Sober/Configuration/index.html
- Sober FastFlags allowlist and presets: https://github.com/dyokism/sober-fastflags
- Bloxstrap FastFlags guidance: https://github.com/bloxstraplabs/bloxstrap/wiki/A-guide-to-FastFlags/1ce61b0fb908dfab16a4c18105d47060f71d52a2
- Voidstrap project reference: https://github.com/KloBraticc/Voidstrap
