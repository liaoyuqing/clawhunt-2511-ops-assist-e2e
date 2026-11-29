"""Reverse control for AC3.

Flow 3 asserts the mock-vendor record does NOT contain the raw sample phone,
e-mail or confidential paragraph. A green assertion is only meaningful if the
detection is actually sensitive, so this control feeds a RAW (un-redacted)
prompt straight into a mock vendor instance with its own record file and shows
the raw values ARE found there. If redaction were ever bypassed, the AC3 grep
would turn red - this proves it is not a vacuous pass."""
import json
from pathlib import Path

from fastapi.testclient import TestClient

import mock_vendor.server as vendor
from tests.sample_data import SAMPLE_CONFIDENTIAL, SAMPLE_EMAIL, SAMPLE_PHONE


def test_raw_pii_would_be_detected(tmp_path, monkeypatch):
    record = tmp_path / "control_vendor_requests.jsonl"
    monkeypatch.setattr(vendor, "RECORD_PATH", str(record))

    client = TestClient(vendor.app)
    raw_prompt = "\u8054\u7cfb\u4eba %s \u90ae\u7bb1 %s\u3002%s" % (SAMPLE_PHONE, SAMPLE_EMAIL, SAMPLE_CONFIDENTIAL)
    resp = client.post("/v1/chat/completions", json={"model": "mock-1", "messages": [{"role": "user", "content": raw_prompt}]})
    assert resp.status_code == 200

    blob = Path(record).read_text(encoding="utf-8")
    # The control intentionally leaks, so the exact AC3 grep terms are present:
    assert SAMPLE_PHONE in blob
    assert SAMPLE_EMAIL in blob
    assert SAMPLE_CONFIDENTIAL in blob
