"""Minimal review-queue stub (stands in for the S5-GW review queue dependency)."""
import argparse
import json
import os
import time

from fastapi import FastAPI, Request

app = FastAPI(title="review-queue")
QUEUE_LOG = os.environ.get("REVIEW_QUEUE_LOG", "review_queue.jsonl")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/review/enqueue")
async def enqueue(request: Request):
    payload = await request.json()
    with open(QUEUE_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": time.time(), "payload": payload}, ensure_ascii=False) + "\n")
    return {"accepted": True}


def main():
    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=int(os.environ.get("REVIEW_QUEUE_PORT", "8102")))
    parser.add_argument("--host", default=os.environ.get("SERVICE_HOST", "127.0.0.1"))
    args = parser.parse_args()
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()

