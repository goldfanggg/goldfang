# Code signing policy

The Goldfang companion's Windows installer and every program file in it are to be code-signed, so Windows can check
who published it and that it hasn't been changed (Windows 11's Smart App Control blocks unsigned programs outright).

## What is signed

- `GoldfangCompanionSetup-<version>.exe`, the installer, and the uninstaller it writes
- each `.exe`, `.dll` and `.pyd` inside the companion that isn't signed by its own publisher already

Only builds made by this repository's build workflow (`.github/workflows/build-companion.yml`) from its own source are
signed. Nothing built on a personal computer is.

## Who

- Committers and reviewers: the project's maintainer, Vzi
- Approvers (who approve each signing request): Vzi

Every account with access to the repository and to signing uses two-factor sign-in.

## What it contains and where it comes from

- Goldfang's own code (this repository, GPLv3)
- third-party open-source packages, listed with their licences in `THIRD-PARTY-LICENSES.txt` in each build
- quest data from Questie's WoW Forever data (GPLv3) and the CMaNGOS classic-db (GPLv3); see `CREDITS.md`

## Privacy

What the companion sends, and when, is set out in [PRIVACY.md](../PRIVACY.md). It sends nothing until you've chosen to,
and you can turn each kind of sharing off in its settings.
