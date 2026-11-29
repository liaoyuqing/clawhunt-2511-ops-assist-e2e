"""Flow 4 - zero egress: the ops service must only ever reach the model gateway
and the review queue, the egress block log must be empty, and no send-type
endpoint may be invoked."""
import json
from pathlib import Path
from urllib.parse import urlparse


def test_zero_egress(ops_client, runtime):
    # Drive a little traffic so access logs are populated.
    ops_client.post("/api/plans", json={"title": "\u5c0f\u6d4b", "brief": "\u5c0f\u6d4b\u5185\u5bb9", "created_by": "employee-009"})

    access_path = Path(runtime["ops_egress_access"])
    assert access_path.exists(), "ops egress access log missing"
    lines = [json.loads(x) for x in access_path.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert lines, "no outbound calls recorded"

    allowed_hosts = {urlparse(runtime["gateway_url"]).netloc, urlparse(runtime["queue_url"]).netloc}
    for rec in lines:
        assert rec["host"] in allowed_hosts, "unexpected outbound host: %s" % rec["host"]
        assert "/send" not in rec["path"].lower()

    # Block log must be empty: the allow-list never refused anything.
    block_path = Path(runtime["ops_egress_block"])
    block_text = block_path.read_text(encoding="utf-8") if block_path.exists() else ""
    assert block_text.strip() == "", "egress block log is not empty: %s" % block_text

    # No send-type endpoints were hit directly by the ops service (checked above),
    # and the ops access log must contain zero send markers overall.
    blob = access_path.read_text(encoding="utf-8").lower()
    for marker in ("/send", "/sms", "/email", "/notify", "/webhook", "/push"):
        assert marker not in blob

