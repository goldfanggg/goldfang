"""Serve dist/site on 127.0.0.1:8792 with the live site's security headers, to check a page works under them
(2026-11-30: the leaderboard's inline script was blocked by the live CSP and nobody saw it locally)."""
import functools
import http.server
import sys
from pathlib import Path

# keep in step with the goldfangsite vhost's extraHeaders on the VPS
# (server/deploy/site-vhconf.conf: style-src 'self' since the 2026-12-02 security pass)
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
       "connect-src 'self' https://share.goldfang.gg%s; object-src 'none'; base-uri 'self'; form-action 'none'; "
       "frame-ancestors 'none'")
EXTRA = ""   # (a third argument: a local share server the page may call too, the dashboard's preview)


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Content-Security-Policy", CSP % EXTRA)
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()


if __name__ == "__main__":
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "dist/site")
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8792
    EXTRA = " " + sys.argv[3] if len(sys.argv) > 3 else ""
    http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Handler, directory=str(root))).serve_forever()
