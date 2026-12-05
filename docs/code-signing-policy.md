# Code signing policy

The Goldfang companion's Windows installer and every program file in it are to be code-signed, so Windows can check
who published it and that it hasn't been changed (Windows 11's Smart App Control blocks unsigned programs outright).

## What is signed

- `GoldfangCompanionSetup-<version>.exe`, the installer, and the uninstaller it writes
- each `.exe`, `.dll` and `.pyd` inside the companion that isn't signed by its own publisher already

Signing is done with Microsoft's Artifact Signing, on a certificate issued to the project's maintainer after Microsoft
checked their identity. Windows shows that name as the verified publisher. Every signature is timestamped, so a signed
file stays valid after the short-lived certificate behind it is renewed.

Builds are signed in two places, both from this repository's source:

- this repository's build workflow (`.github/workflows/build-companion.yml`), which signs through a federated sign-in
  that Azure accepts only from this repository's `signing` environment (the `main` branch and `v*` tags), with no
  password or key stored anywhere
- the maintainer's own computer, signed in to the same account

## Who

- Committers and reviewers: the project's maintainer, Vzi
- Signing: Vzi, the only person with access to the signing account

Every account with access to the repository and to signing uses two-factor sign-in.

## What it contains and where it comes from

- Goldfang's own code (this repository, GPLv3)
- third-party open-source packages, listed with their licenses in `THIRD-PARTY-LICENSES.txt` in each build
- quest data from Questie's WoW Forever data (GPLv3) and the CMaNGOS classic-db (GPLv3); see `CREDITS.md`

## Privacy

What the companion sends, and when, is set out in [PRIVACY.md](../PRIVACY.md). It sends nothing until you've chosen to,
and you can turn each kind of sharing off in its settings.
