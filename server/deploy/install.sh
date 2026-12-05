#!/bin/sh
# Goldfang shared server on an Ubuntu host that already runs OpenLiteSpeed (the owner's VPS, 2026-11-16).
# Run as root from the folder holding server/ (the deploy copies it to /tmp/goldfang-deploy):
#     sh server/deploy/install.sh share.goldfang.gg            # stage 1: the service, and the vhost on http
#     sh server/deploy/install.sh share.goldfang.gg --https    # stage 2, once DNS points here: certificate, https
# More names for the same server: comma separated (share.goldfang.gg,share.goldfang.io).
# Idempotent: run it again to update the code. Other sites' config is untouched apart from one map line per listener
# and the new virtualHost block; httpd_config.conf is backed up first.
set -eu
NAMES="$1"                 # one or more names, comma separated: share.goldfang.gg[,share.goldfang.io]
DOMAIN="${NAMES%%,*}"      # the first: the certificate's name, and the health checks'
STAGE="${2:-}"
SRC="$(cd "$(dirname "$0")/../.." && pwd)"
LSWS=/usr/local/lsws
CONF=$LSWS/conf/httpd_config.conf
VH=$LSWS/conf/vhosts/goldfang

# 0. the address hashes' key must be there first: the server won't start without it (2026-11-29, the security pass;
#    server/deploy/README.md). Checked, never made or printed here
if ! grep -q '^GOLDFANG_IP_SECRET=.\{32,\}' /etc/goldfang/ip.env 2>/dev/null; then
    echo "missing /etc/goldfang/ip.env with GOLDFANG_IP_SECRET (32+ characters): see server/deploy/README.md" >&2
    exit 1
fi

# 1. user, folders, code
id goldfang >/dev/null 2>&1 || useradd --system --home /var/lib/goldfang --shell /usr/sbin/nologin goldfang
install -d -o goldfang -g goldfang -m 750 /var/lib/goldfang
install -d -m 755 /opt/goldfang/server /var/www/goldfang-acme/.well-known/acme-challenge
install -m 644 "$SRC"/server/*.py /opt/goldfang/server/   # (every module: dash.py since 2026-12-02)
for f in "$SRC"/server/*.py; do python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" "$f"; done
# the service's drop-ins: its hardening, and where its secrets are (the .env files themselves are made by hand, never here)
install -d -m 755 /etc/systemd/system/goldfang-share.service.d
install -m 644 "$SRC"/server/deploy/goldfang-share.service.d/*.conf /etc/systemd/system/goldfang-share.service.d/
python3 -c "import ast,sys; ast.parse(open('/opt/goldfang/server/app.py').read())"

# 2. the service and the daily backup
install -m 644 "$SRC/server/deploy/goldfang-share.service" "$SRC/server/deploy/goldfang-backup.service" \
    "$SRC/server/deploy/goldfang-backup.timer" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now goldfang-share.service goldfang-backup.timer
systemctl restart goldfang-share.service
sleep 2
curl -fsS http://127.0.0.1:8787/v1/health >/dev/null && echo "service: up on 127.0.0.1:8787"

# 3. the OpenLiteSpeed virtual host, mapped to every name (first: the certificate's), http only until there's a certificate
MAPS="$(echo "$NAMES" | tr ',' ' ')"
install -d -o lsadm -g nogroup -m 755 "$VH"
if [ ! -f "$VH/vhconf.conf" ] || ! grep -q "^vhssl" "$VH/vhconf.conf"; then
    # no https redirect and no vhssl block yet: its certificate files don't exist
    sed -e '/^rewrite  {/,/^}/d' -e '/^vhssl  {/,/^}/d' "$SRC/server/deploy/vhconf.conf" > "$VH/vhconf.conf"
    chown lsadm:nogroup "$VH/vhconf.conf"
fi
if ! grep -q "^virtualHost goldfang{" "$CONF" || ! grep -q "map  *goldfang $MAPS\$" "$CONF"; then
    cp "$CONF" "$CONF.before-goldfang.$(date +%Y%m%d%H%M%S)"
    # the vhost block goes before the first listener (once); each listener maps the names to it (old map lines replaced)
    has=$(grep -c "^virtualHost goldfang{" "$CONF" || true)
    awk -v maps="$MAPS" -v has="$has" '
        /^ *map +goldfang / { next }
        /^listener / && !added && has == 0 { print "virtualHost goldfang{\n    vhRoot                   /var/www/goldfang-acme/\n    allowSymbolLink          0\n    enableScript             0\n    restrained               1\n    setUIDMode               0\n    chrootMode               0\n    configFile               conf/vhosts/goldfang/vhconf.conf\n}\n"; added = 1 }
        { print }
        /^listener (Default|Defaultssl) *\{/ { print "    map                      goldfang " maps }
    ' "$CONF" > "$CONF.new"
    mv "$CONF.new" "$CONF"
    chown lsadm:nogroup "$CONF"
fi
$LSWS/bin/lswsctrl restart >/dev/null   # graceful: no dropped connections
sleep 3
curl -fsS -H "Host: $DOMAIN" http://127.0.0.1/v1/health >/dev/null && echo "vhost: $DOMAIN answers on http"

# 4. https (once DNS points here): the certificate for every name, then the full vhost (https redirect, vhssl)
if [ "$STAGE" = "--https" ]; then
    # shellcheck disable=SC2046
    certbot certonly --webroot -w /var/www/goldfang-acme --cert-name "$DOMAIN" $(for n in $MAPS; do printf -- '-d %s ' "$n"; done) \
        --non-interactive --agree-tos --register-unsafely-without-email --keep-until-expiring --expand
    sed "s/__DOMAIN__/$DOMAIN/g" "$SRC/server/deploy/vhconf.conf" > "$VH/vhconf.conf"
    chown lsadm:nogroup "$VH/vhconf.conf"
    $LSWS/bin/lswsctrl restart >/dev/null
    sleep 3
    curl -fsS "https://$DOMAIN/v1/health" >/dev/null && echo "https: $DOMAIN ok"
fi

# certbot renews by itself (certbot.timer); OpenLiteSpeed must reload to use a renewed certificate
install -d /etc/letsencrypt/renewal-hooks/deploy
if ! grep -qls "lswsctrl\|lshttpd\|litespeed" /etc/letsencrypt/renewal-hooks/deploy/* 2>/dev/null; then
    printf '#!/bin/sh\n%s/bin/lswsctrl restart >/dev/null\n' "$LSWS" > /etc/letsencrypt/renewal-hooks/deploy/lsws-reload.sh
    chmod 755 /etc/letsencrypt/renewal-hooks/deploy/lsws-reload.sh
fi
echo "done"
