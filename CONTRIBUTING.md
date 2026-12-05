# Contributing

AquaStrap version RIP is a desktop Linux application. No website or Pages deployment is part of this repository.

Use Python 3.11+, create a virtual environment, and install `requirements-dev.txt`. Run `python app.py --demo` to work without modifying real Sober/Mocktail files or starting clients. Keep network and install behavior disabled in demo mode.

Before a change:

```bash
python -m ruff format .
python -m ruff check --select F401,F821 .
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
QT_QPA_PLATFORM=xcb xvfb-run -a python -m unittest discover -s tests -v
python -m pip_audit -r requirements.txt
python -m bandit -q -ll *.py
bash -n run.sh installer.sh publish.sh
```

Preserve unknown configuration keys and atomic saves/backups. Do not collect account cookies or passwords. Launch processes with argument lists, never shell interpolation. Installation must remain explicitly confirmed, user-scoped and limited to the fixed official client IDs. Never commit environment files, client data, tokens, credentials, build caches or virtual environments.

Python comments and docstrings are intentionally absent at the requester's direction; put architectural explanations in Markdown. Changes to native integrations need focused tests and honest manual-test notes. The upstream licensing gate in THIRD_PARTY.md must be resolved before a fully open-source public release.
