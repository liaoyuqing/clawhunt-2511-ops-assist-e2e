"""Model gateway: the only component allowed to reach the model vendor.

It forwards each generation request to the mock vendor and records its own
outbound traffic to an egress access log. The ops service talks only to this
gateway, never to the vendor, which is exactly what the zero-egress test proves.
"""
import argparse
import json
import os
import time

import httpx
from fastapi import FastAPI, Request

app = FastAPI(title="model-gateway")
VENDOR_URL = os.environ.get("MOCK_VENDOR_URL", "http://127.0.0.1:8101/v1/chat/completions")
EGRESS_LOG = os.environ.get("GATEWAY_EGRESS_LOG", "gateway_egress.jsonl")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/v1/chat")
async def chat(request: Request):
    payload = await request.json()
    task = payload.get("task", "generic")
    prompt = payload.get("prompt", "")
    with open(EGRESS_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": time.time(), "task": task}, ensure_ascii=False) + "\n")
    resp = httpx.post(VENDOR_URL, json={"model": "mock-1", "task": task, "messages": [{"role": "user", "content": prompt}]}, timeout=30.0)
    resp.raise_for_status()
    return resp.json()


def main():
    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=int(os.environ.get("GATEWAY_PORT", "8100")))
    parser.add_argument("--host", default=os.environ.get("SERVICE_HOST", "127.0.0.1"))
    args = parser.parse_args()
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()

