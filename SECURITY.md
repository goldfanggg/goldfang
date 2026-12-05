# Security

If you find a security problem in Goldfang, the companion, the share server or goldfang.gg, please report it privately
rather than in a public issue or channel.

- **GitHub:** the repository's Security tab, "Report a vulnerability" (a private report only the maintainer sees).
- **Discord:** message a moderator on the Goldfang Discord (https://discord.gg/FWYU4E5hZf) and say it's a security
  report; we'll move it somewhere private.

Please include what you found, how to reproduce it, and what version you were on (`/gf check`'s first line in game). We'll reply within a few days and credit you in the changelog if you'd like.

## What's in scope

- The addon (`addon/`): it makes no internet connections; party messages it reads are treated as untrusted.
- The companion (`wowgold/`): its updates are signed, and it won't install one that isn't.
- The share server (`server/`) and the website.

Not in scope: the game itself, other addons, and reports that need someone else's PC or account already in your hands.
