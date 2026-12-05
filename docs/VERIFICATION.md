# RIP.1 verification

## Executed

Validated in an isolated Linux sandbox using Python 3.13 and a fresh virtual environment with the exact runtime versions from `requirements.txt`: PySide6 Essentials 6.12.1, Shiboken6 6.12.1 and Pillow 13.0.0.

| Check | Result |
| --- | --- |
| Fresh `bash run.sh --help` | Local venv creation, pinned dependency installation and CLI startup passed |
| Qt offscreen regression suite | **54 tests passed** |
| X11/Xvfb regression suite | **54 tests passed** |
| Ruff F401/F821 | Passed |
| Ruff format check | Passed |
| Python byte compilation | Passed |
| Bash syntax for run/install/publish scripts | Passed |
| Runtime dependency audit (`pip-audit`) | **No known vulnerabilities found** in the pinned dependency set at scan time |
| Bandit application scan | 0 high, 0 medium, 6 low findings; reviewed subprocess import/use warnings |
| Public catalog live smoke | All 8 starter experiences resolved metadata and artwork |
| Public search live smoke | Search for `doors` returned 24 results |
| Visual inspection | Home, Games and Setup screenshots inspected; other pages covered by UI regression tests |

The low Bandit findings are B404 imports of subprocess and B603 process calls in `health.py` / `launch.py`. Their arguments are fixed client IDs, validated numeric game IDs or binaries resolved through the local PATH. They use argument arrays, not `shell=True`. These are not ignored as proof of safety; a compromised PATH or host can still execute untrusted local binaries.

Tests cover configuration backups/unknown-key retention, loading lifecycle and failed launches, responsive pages, appearance, keyboard controls, public-link rejection, API/CDN allowlisting, saved-library persistence/rollback/limit, stale search responses, native/Flatpak detection, detection timeouts, trusted Flathub remotes, installer post-checks/cancellation/platform restrictions, Flatpak experience URI argument forwarding and Discord frame validation. No regression test performs a real package installation or signs into an account.

Earlier test runs caught outdated launch assumptions and an asynchronous test setup race; both were fixed before the passing runs above. The original dependency range admitted known-vulnerable Pillow releases. It was replaced with the audited pinned dependency set; no advisory was suppressed.

## Not validated end to end

- Actual Sober/Vinegar Flatpak downloads or installation on a user's machine.
- First-run Roblox installation, account authentication or a real game join.
- Native Sober URI acceptance across package variants; the current argv handoff must be tested on the target installation.
- Studio compatibility, real GPU/driver requirements and Roblox service changes.
- Live Discord presence and real font-overlay installation on an account-bearing desktop.
- Wayland compositor behavior, screen-reader output or ARM clients.
- GitHub-hosted execution of the included CI workflow, repository creation or remote push.

Screenshots are isolated preview windows. The Games showcase uses real public metadata/artwork; no Roblox credentials were supplied. The Setup showcase explicitly shows demo mode and does not pretend that package installation succeeded.

## Publication gates

1. Safe GitHub authorization is not available in this environment. The exposed token is not used or stored.
2. The starting repository has no license file. Full-project licensing and bundled artwork rights must be authorized by their owners before publication as a fully open-source project.

`publish.sh` refuses publication while `LICENSE_PENDING` exists or a full-project `LICENSE` is absent. No website, HTML app, Pages configuration or Pages workflow has been created.
