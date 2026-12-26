"""The companion's web requests, made safe in one place (2026-11-29, the security pass):

  * a redirect is followed only to the same host over https: urllib's own handler copies every header across, so an
    install token, the admin key or a Battle.net bearer token would follow a redirect anywhere, plain http included;
  * answers are read up to a size, and gzip is unpacked up to a size (a server gone wrong can't fill the memory).
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
import zlib

MAX_READ = 64_000_000        # bytes: an answer (the price feed is ~10 MB packed)
MAX_UNPACKED = 300_000_000   # bytes: what a gzip may unpack to


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urllib.parse.urlparse(req.full_url), urllib.parse.urlparse(newurl)
        if new.scheme != "https" or new.hostname != old.hostname:
            raise urllib.error.HTTPError(req.full_url, code, f"redirect to another place refused ({new.hostname})",
                                         headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_SameHostRedirect)


def urlopen(req, timeout: float = 60):
    """urllib.request.urlopen with redirects kept to the same host over https"""
    return _opener.open(req, timeout=timeout)


def read(resp, limit: int = MAX_READ) -> bytes:
    """the answer's body, refused past limit bytes"""
    data = resp.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"answer too big (over {limit // 1_000_000} MB)")
    # (http.client says nothing when a sized read is cut short: 2026-12-22, the product review)
    left = getattr(resp, "length", None)
    if isinstance(left, int) and left > 0:
        raise ConnectionError(f"the connection dropped with {left} bytes to go")   # (tried again: bnet.Client.get)
    return data


def gunzip(data: bytes, limit: int = MAX_UNPACKED) -> bytes:
    """gzip unpacked, refused past limit bytes (a gzip bomb)"""
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    out = d.decompress(data, limit + 1)
    if len(out) > limit or d.unconsumed_tail:
        raise ValueError(f"unpacked too big (over {limit // 1_000_000} MB)")
    out += d.flush()
    if not d.eof:
        raise ValueError("cut short")
    return out


def read_dict(path) -> dict:
    """a small state file's fields. ValueError when it holds anything but a set of fields, as when it can't be read: the
    callers start over from none (a list or a number there stopped the companion's window; 2026-12-22, the review)"""
    got = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(got, dict):
        raise ValueError(f"{path.name}: not a set of fields")
    return got
