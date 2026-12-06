# Changelog

All notable changes to AquaStrap are documented here.

## RIP.1 — AquaStrap

**Display name:** AquaStrap  
**Version codename:** RIP  
**Intended repository name:** AquaStrap

### Added
- Games page with public Roblox game search.
- Direct game joining.
- Saved game library with support for up to 100 games.
- Public game-link and Place ID input.
- Setup page for installing missing clients.
- F8 in-game menu (Vet).

### Improved
- Actual Sober and Vinegar installation detection.
- Home page warning when a required client is missing.
- Cleaner Home layout and reduced sidebar text.
- Updated UI and visual presentation.
- Updated installation commands.
- Confirmed user-scoped Flatpak installation and updates.
- Trusted remote verification, cancellation handling, and post-install detection.

### Retained
- Sober and Mocktail configuration.
- FastFlags and presets.
- Font management.
- Discord integration.
- Appearance customization.
- Loading screens.
- Red logo and abstract wallpaper pairing.

### Technical
- Python 3.11+ support.
- Updated and pinned runtime dependencies following dependency audit findings.
- Same-user Discord IPC checks.
- Frame-size validation.
- Expanded regression test suite.
- Updated repository documentation.
- App-only CI.
- Publication helper.

### Known Limitations
- Publication is pending safe authentication and confirmation of inherited code and artwork licensing.
- Live client installation still requires manual testing.
- Real Roblox game joining still requires manual testing.

---

## VET.1 — AquaStrap Vet

### Added
- F8 in-game menu accessible directly inside Roblox.
- Dedicated in-game interface for quick access to Vet features.
- Updated installation command for easier setup.

### Improved
- Completely updated user interface.
- Improved visual consistency across the application.
- Refined interface layout and presentation.
- Improved installation experience.
- Updated version-specific installation process.

### Changes
- Introduced the Vet version as a separate AquaStrap release.
- Updated the overall user experience.
- Established a separate installation and removal structure for Vet.

### Notes
- Vet is distributed separately from Rip.
- Installing both versions simultaneously is not recommended.
- Use the Vet-specific installer and uninstall commands.
