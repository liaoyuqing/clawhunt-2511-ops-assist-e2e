"""Flow 2 - channel copy across 4 channels, all L2; drafter self-approval is
forbidden (SELF_APPROVAL_FORBIDDEN) and a supervisor approval makes it effective."""

CHANNELS = ["wechat", "website", "sms", "email"]


def test_four_channels_all_l2_and_approval_rules(ops_client):
    resp = ops_client.post("/api/copy", json={
        "brief": "\u672c\u6708\u4f1a\u5458\u8d44\u6e90\u5bf9\u63a5\u4e13\u573a\u6d3b\u52a8\u4ecb\u7ecd",
        "drafter_id": "drafter-100",
        "channels": CHANNELS,
    })
    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    assert len(items) == 4
    assert [it["channel"] for it in items] == CHANNELS
    for it in items:
        assert it["risk_level"] == "L2"
        assert it["status"] == "pending_review"

    for it in items:
        cid = it["id"]
        self_appr = ops_client.post("/api/copy/%s/approve" % cid, json={"approver_id": "drafter-100", "approver_role": "employee"})
        assert self_appr.status_code == 403, self_appr.text
        assert self_appr.json()["detail"] == "SELF_APPROVAL_FORBIDDEN"

        sup = ops_client.post("/api/copy/%s/approve" % cid, json={"approver_id": "supervisor-200", "approver_role": "supervisor"})
        assert sup.status_code == 200, sup.text
        assert sup.json()["status"] == "effective"

