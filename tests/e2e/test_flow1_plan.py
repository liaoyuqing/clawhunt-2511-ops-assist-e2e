"""Flow 1 - activity plan: generate -> pending_review -> employee confirm ->
effective -> export Word returns 200."""


def test_plan_lifecycle_and_docx_export(ops_client):
    resp = ops_client.post("/api/plans", json={
        "title": "\u5b63\u5ea6\u4f1a\u5458\u4ea4\u6d41\u6d3b\u52a8",
        "brief": "\u9762\u5411\u4f1a\u5458\u4f01\u4e1a\u7684\u7ebf\u4e0b\u4ea4\u6d41\u6d3b\u52a8\u521d\u7a3f",
        "created_by": "employee-001",
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    pid = body["id"]
    assert body["status"] == "pending_review"
    assert body["risk_level"] == "L1"

    confirm = ops_client.post("/api/plans/%s/confirm" % pid, json={"actor_id": "employee-001", "actor_role": "employee"})
    assert confirm.status_code == 200, confirm.text
    assert confirm.json()["status"] == "effective"

    export = ops_client.get("/api/plans/%s/export.docx" % pid)
    assert export.status_code == 200
    assert export.content[:2] == b"PK"  # docx is a zip container
    assert "wordprocessingml" in export.headers.get("content-type", "")

