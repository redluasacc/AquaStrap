<p align="center">
  <img src="images/AquaStrap/AquaStrap-Discord.png" width="110" alt="AquaStrap red logo">
</p>
<h1 align="center">AquaStrap</h1>
<p align="center"><strong>Made by the community. for the community!</strong><br>A Linux desktop launcher for your games, clients and settings.</p>
<p align="center">RIP.1 · Python 3.11+ · Qt 6 · x86-64 Linux for Sober / Studio</p>

<table>
  <tr>
    <td align="center">
      <strong>AquaStrap RIP</strong><br>
      <img src="screenshots/home.png" width="400">
    </td>
    <td align="center">
      <strong>AquaStrap VET</strong><br>
      <img src="screenshots/home_2.png" width="400">
    </td>
  </tr>
</table>

> **Release status:** the application and local Git repository are prepared; GitHub publication is pending. The intended repository name is **AquaStrap**. New RIP contributions have an MIT grant in `LICENSE-NEW-WORK`; inherited source/artwork rights still require confirmation before the whole project can be described as fully open source. See [licensing and provenance](THIRD_PARTY.md).
## site
**Our Website**

Please note that our website is still under development. You may encounter bugs, errors, or incomplete features while browsing. We appreciate your patience and understanding as we continue improving your experience.

Visit our [official website](https://redluasacc.github.io/AquaStrap/).

there u can view our install command, export preset, and some notes about us

## Play from one place

- **Games:** browse a starter selection, search Roblox, paste a public game link/place ID, save up to 100 games, and send Play directly to Sober.
- **Setup:** check for actual Sober and Studio/Vinegar installations. Install or update missing Flatpak clients after confirmation, with cancellation and a post-install check.
- **Your settings:** Sober settings, Mocktail FastFlags, custom flags, performance presets, JSON import/export and backups.
- **Your look:** red-black glass, the supplied red logo, abstract default wallpaper, custom backgrounds, accent colors, themes, wallpaper positioning, blur, UI scaling and reduced motion.
- **Useful integrations:** Sober font overlays and optional Discord Rich Presence. Presence controls are in Integrations → AquaStrap presence.
- **Clear loading screens:** initialization stages and a separate client-launch handoff screen. A successful handoff is not a claim that Roblox has finished loading.
---
### Our Site (and info about it)
- [Site](#site)
### Getting Started
- [Introduction](#aquastrap-version-rip)
- [Quick Start](#quick-start)
- [Install Rip](#install-rip)
- [Install Vet](#install-vet)
- [Uninstall Rip](#uninstall-rip)
- [Uninstall Vet](#uninstall-vet)

### Usage & Features
- [Safe Preview / Demo Mode](#safe-preview-no-installation)
- [Linux Requirements](#linux-requirements)
- [Optional Desktop Installation](#optional-desktop-menu-install)
- [First Launch Guide](#first-launch)

### Showcase
- [Showcase](#showcase)
- [Games & Saved Library](#games-and-saved-library)
- [Setup](#setup-without-guesswork)
- [Appearance & Themes](#appearance)
- [Loading & Handoff](#loading-and-handoff)

### Advanced
- [Configuration & Migration](#configuration-and-migration)
- [Development & Verification](#development-and-verification)
- [Project Layout](#layout)
- [Publishing to GitHub](#publishing-to-github)
- [Credits & Licensing](#credits-and-licensing)

---



AquaStrap does not request Roblox passwords or cookies. Sign in within the client itself. Roblox/Flathub access requires the internet; saved games remain visible offline, but joining a game still requires Roblox connectivity.
## Quick Start

AquaStrap comes in two versions: **Rip** and **Vet**. Choose ONE version to install. Do not install both, as this may cause conflicts and make troubleshooting more difficult.

### Install Rip

**Using curl:**
```bash
curl -fsSL https://redluasacc.github.io/AquaStrap/rip.sh | bash
```

**Using wget (if curl is unavailable):**
```bash
wget -qO- https://redluasacc.github.io/AquaStrap/rip.sh | bash
```

### Install Vet

**Using curl:**
```bash
curl -fsSL https://redluasacc.github.io/AquaStrap/vet/vet.sh | bash
```

**Using wget (if curl is unavailable):**
```bash
wget -qO- https://redluasacc.github.io/AquaStrap/vet/vet.sh | bash
```

**Important:** Only install one version. Installing both is not recommended.

---

## How to Uninstall

The uninstall commands depend on which version of AquaStrap you installed.

### Uninstall Vet

Run the following commands:

```bash
rm -rf ~/.local/share/aquastrap-vet
rm -f ~/.local/bin/aquastrap-vet
rm -f ~/.local/share/applications/aquastrap-vet.desktop
update-desktop-database ~/.local/share/applications 2>/dev/null || true
```

### Uninstall Rip

Run the following commands:

```bash
rm -rf ~/.local/share/aquastrap
rm -f ~/.local/bin/aquastrap
rm -f ~/.local/share/applications/aquastrap.desktop
rm -f ~/.local/bin/rip.sh
```

---

## Safe Preview (No Installation)

You can preview AquaStrap without saving changes or installing anything.

```bash
bash run.sh --demo
bash run.sh --demo --page games
bash run.sh --demo --page setup
```

### What does Demo Mode do?

Demo mode uses temporary configuration and preferences, simulated client loading, and an offline starter catalog.

It does not:
- Start clients.
- Install packages or fonts.
- Connect to Discord.

Screenshots are isolated previews. The Games showcase additionally loads real, publicly available Roblox metadata and artwork without requiring an account.
### Linux requirements

- Python **3.11+**, `venv`, `pip` and a working graphical Linux session.
- Qt system libraries. Parrot/Debian/Ubuntu users may need:

```bash
sudo apt install python3-venv libxcb-cursor0 libxkbcommon-x11-0 libegl1 libgl1 libdbus-1-3
```

The Python selected by `python3` must be 3.11 or newer. Some older distributions need a newer supported Python or distribution upgrade. Python 3.11+ is required by the updated Pillow dependency.

- Sober/Vinegar installation support targets **x86-64 Linux**. Their own hardware, graphics-driver and kernel requirements still apply. See the [Sober installation guide](https://vinegarhq.org/Sober/Installation.html) and [Vinegar installation guide](https://vinegarhq.org/Vinegar/Installation.html).
- The launcher checks for native executables as well as Flatpak packages. A `flatpak` executable alone is not considered an installed client.

### Optional desktop-menu install

```bash
bash installer.sh
~/.local/bin/aquastrap
```

The installer copies the app into `~/.local/share/aquastrap`, creates `~/.local/bin/aquastrap` and adds a desktop entry. Run the command in a terminal once to finish Python dependency setup. It does not replace existing Sober settings or AquaStrap preferences.

To remove the launcher only:

```bash
rm -rf -- "$HOME/.local/share/aquastrap"
rm -f -- "$HOME/.local/bin/aquastrap" "$HOME/.local/share/applications/aquastrap.desktop"
```

This intentionally leaves game clients and configuration intact.

## First launch

1. Open **Setup**. Missing Sober or Studio is shown as **Not installed**.
2. Choose **Install** and confirm the download. AquaStrap adds the official Flathub remote for your user if necessary and installs the selected package without sudo.
3. If Flatpak itself is missing, install it through your distro first. On Parrot/Debian/Ubuntu: `sudo apt install flatpak`. Then choose **Check again**. Other distros: [Flatpak setup](https://flatpak.org/setup/).
4. Launch Sober or Studio and complete the client's own first-run setup/sign-in. Flatpak package installation alone does not finish that setup.
5. Open **Games**, search, or choose **Add link**. **Save** adds/removes a favorite; **Play** hands the selected experience to Sober. Installed clients may still need first-run initialization before a direct join works.

**Update / repair** reinstalls or updates the Flatpak package; it does not delete client data or promise to fix every graphics, account or Roblox compatibility problem. Native installations must be updated with their own package manager. Unexpected user-level Flathub URLs are rejected rather than silently trusted.

## Showcase

### Games and saved library

![Games, live public artwork in an isolated preview](screenshots/games.png)

Public game links look like `https://www.roblox.com/games/189707/Natural-Disaster-Survival`. Private-server links, share codes and authentication-bearing links are intentionally unsupported. Search currently returns up to 24 results without pagination. The starter list is curated, not a live Roblox ranking.

### Setup without guesswork

![Setup in demo mode](screenshots/setup.png)

### Appearance

![Appearance controls](screenshots/appearance.png)

Glass samples and blurs the **app's wallpaper**, not the desktop behind the window. Reduced motion disables decorative animation. Keyboard focus and accessible control names are retained; a real screen-reader/Wayland session has not yet been validated.

### Loading and handoff

![Client handoff preview](screenshots/launch.png)

## Configuration and migration

- AquaStrap preferences/library: `$XDG_CONFIG_HOME/aquastrap/settings.json`, falling back to `~/.config/aquastrap/settings.json`.
- Sober settings: `~/.var/app/org.vinegarhq.Sober/config/sober/config.json`.
- Mocktail flags: `$XDG_CONFIG_HOME/mocktail/fflags.json`, falling back to `~/.config/mocktail/fflags.json`.
- Font overlays are managed through the existing Sober integration; they do not modify desktop fonts or download Roblox APKs.

Close Sober before editing its configuration. Unknown keys are preserved. Existing config files are backed up beside the original before atomic replacement. Old appearance preferences remain readable; the legacy theme key `Version R` and existing image filenames are intentionally retained for compatibility. The displayed app name is **AquaStrap version RIP**.

FastFlags are not guaranteed performance improvements. Roblox/Sober may ignore or change supported flags. Export a backup and use settings you understand. Existing Discord settings are preserved; disable presence in Integrations if you do not want activity shared with your local Discord client. Its application ID is public metadata, not an authentication secret.

## Development and verification

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
QT_QPA_PLATFORM=xcb xvfb-run -a python -m unittest discover -s tests -v
python -m ruff check --select F401,F821 .
python -m ruff format --check .
python -m pip_audit -r requirements.txt
python -m bandit -q -ll *.py
```

Install `xvfb` through your distro for the X11 test command. See [verification results and untested boundaries](docs/VERIFICATION.md), [contributing](CONTRIBUTING.md), [security](SECURITY.md) and [changelog](CHANGELOG.md).

### Layout

| Area | Files |
| --- | --- |
| Startup, window, loading | `app.py`, `startup.py`, `ui.py`, `loading.py` |
| Games, safe links, launch | `games.py`, `game_links.py`, `launch.py` |
| Detection and confirmed install | `health.py` |
| Config and integrations | `config_store.py`, `app_config.py`, `models.py`, `discord_rpc.py`, `sober_fonts.py` |
| Appearance and controls | `theme.py`, `widgets.py`, `visual_settings.py`, `assets.py` |
| Tests and showcase | `tests/`, `screenshots/` |

## Publishing to GitHub

Publication has **not** been performed from this environment. Do not reuse a token that was exposed in chat. Revoke it, and use GitHub CLI's browser sign-in on your own computer.

1. Confirm you own or have permission to relicense all inherited code and bundled artwork. Resolve `THIRD_PARTY.md`, add the authorized full-project `LICENSE` and remove `LICENSE_PENDING` only when those rights are established.
2. From a Git checkout, review and commit those licensing changes. If starting from a ZIP, initialize a repository with `git init -b main`, review `git add .`, and commit first. Do not commit your environment, client files or credentials.
3. Install GitHub CLI, run `gh auth login` using the browser flow, and run `bash publish.sh`.

The helper creates a **public repository named `AquaStrap`** in the authenticated account and pushes the local branch. It refuses to overwrite an existing origin. If that repository already exists, review its contents and configure/push manually—do not force-push blindly. No Pages site or deployment is created.

## Credits and licensing

Based on [whitehatap1x-tech/aqua](https://github.com/whitehatap1x-tech/aqua), starting at `6bcb05d122ba3f685174b715460d4981a9529316`, with existing configuration services preserved. Full-project licensing is pending original rights-holder confirmation; see [THIRD_PARTY.md](THIRD_PARTY.md) and [LICENSE-NEW-WORK](LICENSE-NEW-WORK).

Independent software. Not affiliated with Roblox, VinegarHQ or Discord. Sober is a separate closed-source client; Studio and all third-party dependencies retain their own licenses.
