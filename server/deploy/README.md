# Deploying the Goldfang shared server

For an Ubuntu host that already runs OpenLiteSpeed on ports 80 and 443 next to other sites. The server is
`server/app.py` (Python standard library only, 3.10 or newer), run as its own user on `127.0.0.1:8787`. OpenLiteSpeed
answers for its name over https and passes `/v1/` to it.

| File | What |
|---|---|
| `install.sh` | the whole setup; run it again to update the code |
| `goldfang-share.service` | the server, restarted if it stops, limited to its data folder `/var/lib/goldfang` |
| `goldfang-backup.service` / `.timer` | a consistent, gzip-compressed copy of the database every night at 04:20, 7 kept (restore: `gunzip -k`) |
| `vhconf.conf` | the OpenLiteSpeed virtual host: `/v1/` to the server, the certbot challenge, https only, no access log |

## Steps

1. A DNS **A record** for the name (e.g. `share` on goldfang.gg) pointing at the host.
2. Copy `server/` to the host and run, as root, from the folder holding it:

   ```bash
   sh server/deploy/install.sh share.goldfang.gg
   ```

   This sets up the service and serves the name over http. Other sites' settings are untouched: one `map` line is
   added to each listener and one `virtualHost` block is added, after a dated backup of `httpd_config.conf`.
3. Once the name resolves publicly, run it again with `--https`. That gets a Let's Encrypt certificate, turns on https
   and redirects http to it. certbot renews the certificate by itself.

More names for the same server: `share.goldfang.gg,share.goldfang.io` (the first is the certificate's name).

## The address key

The server limits new installs and reports per player address, and keeps those addresses only as an HMAC keyed with
`GOLDFANG_IP_SECRET` (cleared after a day). The key lives in `/etc/goldfang/ip.env`, owned by root, mode 600, and is
never printed or logged; the server refuses to start without it (32 characters or more), and `install.sh` stops
before changing anything if it's missing. Make it once:

```bash
install -d -m 700 /etc/goldfang
( umask 077; printf 'GOLDFANG_IP_SECRET=%s\n' "$(openssl rand -hex 32)" > /etc/goldfang/ip.env )
```

A new key only resets the last day's per-address counts. The old `/var/lib/goldfang/ip.secret` file (before
2026-11-29) isn't used any more and can be deleted.

## The price feed

The server sends Goldfang installs the price feed (`wowgold.pricefeed`) once the author's pull has uploaded one. Its
admin key goes in `/etc/goldfang/admin.env` (`GOLDFANG_ADMIN_KEY=...`, owned by root, mode 600); the same key is the
uploading PC's `GOLDFANG_ADMIN_KEY` environment variable. Without the file the server has no feed (503 on upload).
Keep `--behind-proxy` in the service: tokens are limited per player address, and without it every player would share
the web server's.

The producer runs on this server too (`goldfang-prices.service` and `.timer`, hourly at :20): every auction house of the
US and the EU (`--region us,eu`) pulled, worked out and uploaded, one region after the other. Each region has its own
database (`data/pricefeed.sqlite` for the US, `data/pricefeed-eu.sqlite` for the EU: the two regions use the same house
ids), raw folder, feed file and upload. It has its own Python, separate from the system's:

```bash
mkdir -p /opt/goldfang-prices /var/lib/goldfang-prices && chown goldfang:goldfang /var/lib/goldfang-prices
apt-get install -y python3.10-venv
python3 -m venv /opt/goldfang-prices/boot && /opt/goldfang-prices/boot/bin/pip install uv
UV_PYTHON_INSTALL_DIR=/opt/goldfang-prices/python /opt/goldfang-prices/boot/bin/uv python install 3.13
UV_PYTHON_INSTALL_DIR=/opt/goldfang-prices/python /opt/goldfang-prices/boot/bin/uv venv --python 3.13 /opt/goldfang-prices/venv
VIRTUAL_ENV=/opt/goldfang-prices/venv /opt/goldfang-prices/boot/bin/uv pip install pandas==2.3.3 numpy==2.3.4
# the wowgold package (without the local-only guide readers) in /opt/goldfang-prices/wowgold
# /etc/goldfang/blizzard.env: BLIZZARD_CLIENT_ID=... and BLIZZARD_CLIENT_SECRET=... (root, mode 600)
cp goldfang-prices.service goldfang-prices.timer /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now goldfang-prices.timer
journalctl -u goldfang-prices -n 30
```

It keeps 8 days of snapshots a region (the feed uses the last 7) and a day of raw listings. Its database isn't backed up. Only
one place may upload the feed: the author's PC has `produce = false` in its `wowgold.toml`.

## Signing in with Battle.net

Players can sign in with Battle.net (the companion's settings, the dashboard's login) so a new PC keeps their dashboard
and stats; a move code does the same without it. The server uses the price feed's Blizzard client: `bnet.conf` in
`goldfang-share.service.d` reads `/etc/goldfang/blizzard.env` (`BLIZZARD_CLIENT_ID=...`, `BLIZZARD_CLIENT_SECRET=...`,
root only, mode 600). On that client in Blizzard's API Access tool (develop.battle.net, API Access, the client, Redirect
URLs) add `https://share.goldfang.gg/v1/bnet/back`. Without the file the sign-in answers 503 and move codes still work.

The server keeps a hash of each Battle.net account's number keyed with `GOLDFANG_IP_SECRET`, so a new address key
unlinks every Battle.net sign-in (players sign in again; their accounts stay).

## Running it

```bash
systemctl status goldfang-share
journalctl -u goldfang-share -n 50
sudo -u goldfang sh -c 'cd /opt/goldfang && python3 -m server.app --db /var/lib/goldfang/server.sqlite --errors'
# Goldfang's slow moments players sent (by version and tag, worst first; add a version to see only its)
sudo -u goldfang sh -c 'cd /opt/goldfang && python3 -m server.app --db /var/lib/goldfang/server.sqlite --slow'
curl https://share.goldfang.gg/v1/health
```

The published files are rebuilt every hour, in `/var/lib/goldfang/published/`.

### A player asks for their data to be deleted

PRIVACY.md promises it. Ask for the whole install id (in the player's `share.json`): the first 8 characters show in a few
places, so they alone don't prove it's theirs. The first command only shows what would go; the second deletes it, and
can't be undone. `--forget-account` instead of `--forget` takes every PC in the same account.

```bash
sudo -u goldfang sh -c 'cd /opt/goldfang && python3 -m server.app --db /var/lib/goldfang/server.sqlite --forget 1a2b3c4d5e6f'
sudo -u goldfang sh -c 'cd /opt/goldfang && python3 -m server.app --db /var/lib/goldfang/server.sqlite --forget 1a2b3c4d5e6f --yes'
```

Ask them to turn sharing off first, or their companion registers again and shares what's new. The nightly backups hold the
deleted rows for up to 8 days. Reports they sent are also in the team's Discord channel: delete those there by hand. A
blocked install's id and reason stay (`--unblock` removes them), and its family stays blocked with it. A leaderboard name
another PC of the account still shows goes to that PC. Your own installs (`--admin`) are refused.

The admin page takes one Battle.net account: the one linked first on the `--admin` install when that command ran (with
none linked, the first linked on it to sign in there). Run `--admin <id>` once after deploying a version older than this rule.
If your companion's key may have been copied: Get a new key in the companion, remove any PC you don't know
on the dashboard, sign in with Battle.net in the companion, run
`--admin <id>`, then log in on the admin page. Every admin login made before ends with it.

### Trust (2026-12-01)

Each install's numbers are weighed: by the days it has uploaded on (full at a week) and by how well its quest money
and prices agree with the rest's (nothing at half or less, once it has 5 in common). Medians are weighted, a quest's
money or a price far from the rest's is left out, and a published number moves at most 1.5 times in a day (prices
excepted). After each publish, `/var/lib/goldfang/trust-<region>.json` notes how it went.

```bash
# how much each install counts (lowest first), what the daily limit held back, what was left out, who's blocked
sudo -u goldfang sh -c 'cd /opt/goldfang && python3 -m server.app --db /var/lib/goldfang/server.sqlite --trust'
# leave an install (its first 6+ characters, as --trust shows them) and its family out of everything shared
sudo -u goldfang sh -c 'cd /opt/goldfang && python3 -m server.app --db /var/lib/goldfang/server.sqlite --block 1a2b3c --why "made-up prices"'
sudo -u goldfang sh -c 'cd /opt/goldfang && python3 -m server.app --db /var/lib/goldfang/server.sqlite --unblock 1a2b3c'
```
