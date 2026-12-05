# Security

No software is guaranteed vulnerability-free. Do not publish tokens, cookies, passwords, local client JSON, account-bearing links or full unredacted logs in issues.

## Design boundaries

- AquaStrap never asks for a Roblox password or session cookie. Authenticate inside Sober or Studio, not here.
- Catalog requests use public Roblox APIs and HTTPS Roblox CDN hosts. Redirects and network cookie loading/saving are disabled; requests have a 10-second transfer timeout and 2 MB response limit. Artwork is checked before display and limited to 1 megapixel.
- Game links are reduced to validated numeric public place IDs. Private-server/share/account-bearing links are not supported. Joining uses subprocess argument arrays, not a shell.
- Installation is opt-in, from the fixed Flathub URL, for the current user. Existing unexpected user-level `flathub` remotes are rejected. No sudo execution, APK downloads, filesystem permission overrides or data deletion is performed by the app. Flathub signing keys are initially trusted through the official HTTPS remote file.
- An Update / repair action installs or updates the Flatpak package. It cannot fix every runtime, GPU, account or Roblox-service problem.
- Config saves use temporary replacement and preserve unknown keys. Existing Sober configs are backed up. User-selected exports may contain local paths or custom settings; review before sharing.
- Discord presence is optional, uses local Unix IPC, validates same-user socket ownership/peer UID on Linux and caps incoming frames at 1 MB. Same-user malicious processes and compromised clients are outside this boundary.
- Client discovery trusts executables in the current PATH and the installed Flatpak command. Do not launch with an untrusted PATH or as root.

## Reporting

Do not open a public issue containing an exploit or sensitive data. Once a repository is published, use its private vulnerability reporting if enabled; otherwise contact the verified maintainer privately. No unverified reporting address is supplied in this package.

## Release review

See `docs/VERIFICATION.md` for executed checks and limitations. Dependency audit results describe known published advisories at scan time only. Runtime network APIs, Flatpak/Flathub, Qt system libraries, Roblox clients and host configuration have their own attack surfaces.

If a token was pasted into a chat or issue, revoke it. Never embed credentials into a remote URL or source file. Use GitHub CLI's browser authorization flow on your own machine.
