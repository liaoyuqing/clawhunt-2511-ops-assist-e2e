"""Operations-assist service: generation -> review -> effective, plus redaction.

All outbound traffic is funneled through EgressClient with an allow-list of
exactly two destinations (model gateway, review queue). The model vendor is
reached only by the gateway, never by this service.
"""
import io
from typing import List, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .config import Settings
from .egress import EgressClient
from .redact import CONFIDENTIAL_TOKEN, redact, restore
from .store import Store


class Segment(BaseModel):
    visibility: Literal["public", "internal"] = "public"
    text: str


class PlanCreate(BaseModel):
    title: str
    brief: str
    created_by: str


class ActorAction(BaseModel):
    actor_id: str
    actor_role: str = "employee"


class CopyCreate(BaseModel):
    brief: str
    drafter_id: str
    channels: List[str] = Field(default_factory=lambda: ["wechat", "website", "sms", "email"])


class CopyApprove(BaseModel):
    approver_id: str
    approver_role: str = "supervisor"


class MinutesCreate(BaseModel):
    title: str
    uploader_id: str
    segments: List[Segment]


def create_app() -> FastAPI:
    cfg = Settings()
    store = Store(cfg.database_url)
    allowed = [EgressClient._netloc(cfg.gateway_base_url), EgressClient._netloc(cfg.review_queue_base_url)]
    egress = EgressClient(allowed, cfg.egress_access_log, cfg.egress_block_log)
    app = FastAPI(title="ops-assist")

    def gw_generate(task: str, prompt: str) -> str:
        data = egress.post(cfg.gateway_base_url.rstrip("/") + "/v1/chat", {"task": task, "prompt": prompt})
        return data["choices"][0]["message"]["content"]

    def review_enqueue(kind: str, artifact_id: str, risk: str):
        try:
            egress.post(
                cfg.review_queue_base_url.rstrip("/") + "/api/review/enqueue",
                {"kind": kind, "artifact_id": artifact_id, "risk_level": risk},
            )
        except Exception:  # review queue is best-effort for the artifact lifecycle
            pass

    @app.get("/health")
    def health():
        return {"status": "ok"}

    # ---- Flow 1: activity plan ----
    @app.post("/api/plans")
    def create_plan(body: PlanCreate):
        content = gw_generate("plan", "\u6d3b\u52a8\u65b9\u6848\uff1a%s\n%s" % (body.title, body.brief))
        pid = store.create("plan", "pending_review", "L1", {"content": content, "title": body.title},
                           body.created_by, cfg.org_id, cfg.site_id)
        review_enqueue("plan", pid, "L1")
        return {"id": pid, "status": "pending_review", "risk_level": "L1", "content": content}

    @app.post("/api/plans/{pid}/confirm")
    def confirm_plan(pid: str, body: ActorAction):
        row = store.get(pid)
        if row is None:
            raise HTTPException(status_code=404, detail="PLAN_NOT_FOUND")
        if row["status"] != "pending_review":
            raise HTTPException(status_code=409, detail="INVALID_STATE")
        if body.actor_role != "employee":
            raise HTTPException(status_code=403, detail="EMPLOYEE_CONFIRM_REQUIRED")
        store.update(pid, status="effective")
        return {"id": pid, "status": "effective"}

    @app.get("/api/plans/{pid}/export.docx")
    def export_plan(pid: str):
        row = store.get(pid)
        if row is None:
            raise HTTPException(status_code=404, detail="PLAN_NOT_FOUND")
        if row["status"] != "effective":
            raise HTTPException(status_code=409, detail="NOT_EFFECTIVE")
        from docx import Document

        doc = Document()
        doc.add_heading(row["payload"].get("title", "\u6d3b\u52a8\u65b9\u6848"), level=1)
        doc.add_paragraph(row["payload"].get("content", ""))
        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": "attachment; filename=plan.docx"},
        )

    # ---- Flow 2: channel copy, 4 channels, all L2 ----
    @app.post("/api/copy")
    def create_copy(body: CopyCreate):
        items = []
        for channel in body.channels:
            text = gw_generate("copy", "\u6e20\u9053=%s\n%s" % (channel, body.brief))
            cid = store.create("copy", "pending_review", "L2",
                               {"channel": channel, "content": text, "drafter_id": body.drafter_id},
                               body.drafter_id, cfg.org_id, cfg.site_id)
            review_enqueue("copy", cid, "L2")
            items.append({"id": cid, "channel": channel, "status": "pending_review", "risk_level": "L2"})
        return {"items": items}

    @app.post("/api/copy/{cid}/approve")
    def approve_copy(cid: str, body: CopyApprove):
        row = store.get(cid)
        if row is None:
            raise HTTPException(status_code=404, detail="COPY_NOT_FOUND")
        if row["payload"].get("drafter_id") == body.approver_id:
            raise HTTPException(status_code=403, detail="SELF_APPROVAL_FORBIDDEN")
        if row["status"] != "pending_review":
            raise HTTPException(status_code=409, detail="INVALID_STATE")
        store.update(cid, status="effective")
        return {"id": cid, "status": "effective"}

    # ---- Flow 3: meeting minutes, redaction + L1 + retro L2 ----
    @app.post("/api/minutes")
    def create_minutes(body: MinutesCreate):
        mapping: dict = {}
        redacted_parts = []
        for seg in body.segments:
            if seg.visibility == "internal":
                redacted_parts.append("[%s] %s" % (seg.visibility, CONFIDENTIAL_TOKEN))
                continue
            red, m = redact(seg.text)
            mapping.update(m)
            redacted_parts.append("[%s] %s" % (seg.visibility, red))
        safe_text = "\n".join(redacted_parts)
        summary = gw_generate("summarize", safe_text)
        draft = restore(summary, mapping)
        mid = store.create("minutes", "effective", "L1",
                           {"draft": draft, "segment_count": len(body.segments), "title": body.title},
                           body.uploader_id, cfg.org_id, cfg.site_id)
        return {"id": mid, "status": "effective", "risk_level": "L1", "draft": draft}

    @app.post("/api/minutes/{mid}/retro")
    def create_retro(mid: str, body: ActorAction):
        row = store.get(mid)
        if row is None:
            raise HTTPException(status_code=404, detail="MINUTES_NOT_FOUND")
        draft = row["payload"].get("draft", "")
        red, m = redact(draft)
        safe = red.replace(CONFIDENTIAL_TOKEN, CONFIDENTIAL_TOKEN)
        retro_raw = gw_generate("retro", safe)
        retro = restore(retro_raw, m)
        rid = store.create("retro", "pending_review", "L2",
                           {"content": retro, "minutes_id": mid}, body.actor_id, cfg.org_id, cfg.site_id)
        review_enqueue("retro", rid, "L2")
        return {"id": rid, "status": "pending_review", "risk_level": "L2", "content": retro}

    return app

