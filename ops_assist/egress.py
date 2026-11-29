"""Outbound client with a strict allow-list and an audit trail.

Every outbound call made by the ops service goes through EgressClient. Hosts
that are not on the allow-list are refused and written to the block log, which
lets the zero-egress test prove the ops service only ever reached the model
gateway and the review queue (never the model vendor or any send endpoint).
"""
import json
import time
from urllib.parse import urlparse

import httpx

FORBIDDEN_SEND_MARKERS = ("send", "/notify", "/sms", "/email", "/webhook", "/push")


class EgressBlocked(RuntimeError):
    pass


class EgressClient:
    def __init__(self, allowed_netlocs, access_log, block_log):
        self.allowed = set(allowed_netlocs)
        self.access_log = access_log
        self.block_log = block_log

    @staticmethod
    def _netloc(url: str) -> str:
        p = urlparse(url)
        port = p.port or (443 if p.scheme == "https" else 80)
        return "%s:%s" % (p.hostname, port)

    def _append(self, path, record):
        if not path:
            return
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _guard(self, method, url):
        netloc = self._netloc(url)
        parsed = urlparse(url)
        record = {"ts": time.time(), "method": method, "url": url, "host": netloc, "path": parsed.path}
        blocked = netloc not in self.allowed
        send_like = any(m in parsed.path.lower() for m in FORBIDDEN_SEND_MARKERS)
        if blocked or send_like:
            record["reason"] = "host_not_allowed" if blocked else "send_endpoint_forbidden"
            self._append(self.block_log, record)
            raise EgressBlocked("%s blocked (%s)" % (url, record["reason"]))
        self._append(self.access_log, record)
        return True

    def post(self, url, payload):
        self._guard("POST", url)
        resp = httpx.post(url, json=payload, timeout=30.0)
        resp.raise_for_status()
        return resp.json()

