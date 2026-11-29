"""Record-everything mock model vendor.

It intentionally accepts requests from ANY host and records the full JSON body
of each request to a JSONL file. Because the ops service never talks to this
process directly (only the gateway does), the recorded requests are the ground
truth used by the redaction end-to-end test: the file must not contain the raw
sample phone number, e-mail or confidential paragraph text.
"""
import argparse
import json
import os
import time

from fastapi import FastAPI, Request

app = FastAPI(title="mock-vendor")
RECORD_PATH = os.environ.get("MOCK_VENDOR_RECORD", "mock_vendor_requests.jsonl")


def _append(record):
    with open(RECORD_PATH, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


@app.get("/health")
def health():
    return {"status": "ok", "record": RECORD_PATH}


@app.post("/v1/chat/completions")
async def chat(request: Request):
    payload = await request.json()
    _append({"ts": time.time(), "path": "/v1/chat/completions", "payload": payload})
    # Echo the (already de-identified) prompt back so the caller has placeholder
    # tokens to restore locally. The record below still only ever contains the
    # de-identified prompt, never the original phone/e-mail/confidential text.
    messages = payload.get("messages", [])
    prompt = messages[0]["content"] if messages else json.dumps(payload, ensure_ascii=False)
    answer = "\u6c47\u603b\u7a3f\uff08\u6a21\u62df\u5382\u5546\uff09\uff1a" + prompt
    return {"id": "mock-" + str(int(time.time() * 1000)), "choices": [{"message": {"role": "assistant", "content": answer}}]}


def main():
    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=int(os.environ.get("MOCK_VENDOR_PORT", "8101")))
    parser.add_argument("--host", default=os.environ.get("SERVICE_HOST", "127.0.0.1"))
    args = parser.parse_args()
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()

