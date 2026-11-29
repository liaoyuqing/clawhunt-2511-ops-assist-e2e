"""Flow 3 - meeting minutes: upload minutes containing a fictional phone,
e-mail and a non-public paragraph -> segment + summarise -> L1 effective ->
retro draft (L2). Asserts the mock vendor never received the raw phone, e-mail
or confidential text, while the returned draft has phone and e-mail restored."""
import json
from pathlib import Path

from tests.sample_data import MINUTES_SEGMENTS, SAMPLE_CONFIDENTIAL, SAMPLE_EMAIL, SAMPLE_PHONE


def _vendor_blob(path: str) -> str:
    p = Path(path)
    assert p.exists(), "mock vendor record file was not created"
    return p.read_text(encoding="utf-8")


def test_minutes_redaction_and_levels(ops_client, runtime):
    resp = ops_client.post("/api/minutes", json={
        "title": "\u5468\u4f8b\u4f1a\u7eaa\u8981",
        "uploader_id": "assistant-300",
        "segments": MINUTES_SEGMENTS,
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    mid = body["id"]
    assert body["status"] == "effective"
    assert body["risk_level"] == "L1"

    # Draft must have restored the phone and e-mail for internal reading.
    draft = body["draft"]
    assert SAMPLE_PHONE in draft
    assert SAMPLE_EMAIL in draft

    # AC3: the mock vendor record must NOT contain any raw sample PII.
    blob = _vendor_blob(runtime["vendor_record"])
    # The record must be populated (redaction tokens went out) - a green check
    # on an empty file would be meaningless.
    parsed = [json.loads(x) for x in blob.splitlines() if x.strip()]
    assert parsed, "mock vendor recorded no requests"
    assert "\u27e6PHONE:" in blob and "\u27e6EMAIL:" in blob
    # AC3: none of the raw sample values may appear.
    assert SAMPLE_PHONE not in blob
    assert SAMPLE_EMAIL not in blob
    assert SAMPLE_CONFIDENTIAL not in blob

    # Retro draft is a fresh L2 artifact.
    retro = ops_client.post("/api/minutes/%s/retro" % mid, json={"actor_id": "assistant-300", "actor_role": "employee"})
    assert retro.status_code == 200, retro.text
    rbody = retro.json()
    assert rbody["risk_level"] == "L2"
    assert rbody["status"] == "pending_review"

