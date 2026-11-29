"""Reverse control for the zero-egress AC.

Flow 4 shows the ops service only reached the gateway and the queue and that the
block log stayed empty. A green result is only meaningful if the allow-list is
actually enforced, so this control drives EgressClient directly: an unknown host
and a send-like path on an allowed host must both be refused and written to the
block log, while an allowed call is recorded in the access log."""
from pathlib import Path

import pytest

import ops_assist.egress as eg
from ops_assist.egress import EgressBlocked, EgressClient


def test_allowlist_actually_blocks(tmp_path, monkeypatch):
    class _Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"ok": True}

    monkeypatch.setattr(eg.httpx, "post", lambda url, json, timeout: _Resp())

    access = tmp_path / "access.jsonl"
    block = tmp_path / "block.log"
    client = EgressClient({"gateway:8100"}, str(access), str(block))

    # Allowed destination is recorded as an outbound access.
    assert client.post("http://gateway:8100/v1/chat", {"x": 1}) == {"ok": True}
    assert "gateway:8100" in Path(access).read_text(encoding="utf-8")

    # Unknown host is refused and logged.
    with pytest.raises(EgressBlocked):
        client.post("http://unknown-vendor.invalid:9000/v1/chat", {"x": 1})
    # Send-like path is refused even on an allowed host.
    with pytest.raises(EgressBlocked):
        client.post("http://gateway:8100/send/sms", {"x": 1})

    blog = Path(block).read_text(encoding="utf-8")
    assert "host_not_allowed" in blog
    assert "send_endpoint_forbidden" in blog
