"""Launch the full stack (model vendor, gateway, review queue) as real
processes and expose the ops service as an in-process ASGI app that talks to
them over real HTTP. This is the single harness behind all four E2E flows."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _wait_health(url: str, timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            r = httpx.get(url, timeout=1.0)
            if r.status_code == 200:
                return
        except Exception as exc:  # noqa: BLE001
            last = exc
        time.sleep(0.2)
    raise RuntimeError("service at %s did not become healthy: %s" % (url, last))


@pytest.fixture(scope="session")
def stack(tmp_path_factory):
    workdir = tmp_path_factory.mktemp("e2e-runtime")
    vendor_port = _free_port()
    gateway_port = _free_port()
    queue_port = _free_port()

    vendor_record = str(workdir / "mock_vendor_requests.jsonl")
    gateway_log = str(workdir / "gateway_egress.jsonl")
    queue_log = str(workdir / "review_queue.jsonl")

    base_env = dict(os.environ)
    procs = []

    def spawn(module, port, extra):
        env = dict(base_env)
        env.update(extra)
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", module, "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
            cwd=str(REPO_ROOT),
            env=env,
        )
        procs.append(proc)
        return proc

    spawn("mock_vendor.server:app", vendor_port, {
        "MOCK_VENDOR_RECORD": vendor_record,
    })
    spawn("gateway.server:app", gateway_port, {
        "MOCK_VENDOR_URL": "http://127.0.0.1:%d/v1/chat/completions" % vendor_port,
        "GATEWAY_EGRESS_LOG": gateway_log,
    })
    spawn("review_queue.server:app", queue_port, {
        "REVIEW_QUEUE_LOG": queue_log,
    })

    _wait_health("http://127.0.0.1:%d/health" % vendor_port)
    _wait_health("http://127.0.0.1:%d/health" % gateway_port)
    _wait_health("http://127.0.0.1:%d/health" % queue_port)

    runtime = {
        "workdir": workdir,
        "gateway_url": "http://127.0.0.1:%d" % gateway_port,
        "queue_url": "http://127.0.0.1:%d" % queue_port,
        "vendor_record": vendor_record,
        "gateway_log": gateway_log,
        "queue_log": queue_log,
        "ops_egress_access": str(workdir / "ops_egress_access.jsonl"),
        "ops_egress_block": str(workdir / "ops_egress_block.log"),
    }
    yield runtime

    for proc in procs:
        proc.terminate()
    for proc in procs:
        try:
            proc.wait(timeout=10)
        except Exception:  # noqa: BLE001
            proc.kill()


@pytest.fixture(scope="session")
def ops_client(stack):
    from fastapi.testclient import TestClient
    from ops_assist.main import create_app

    # A real database URL wins (PostgreSQL 16 in the compose / CI path); with no
    # DATABASE_URL the run falls back to a throwaway SQLite file and is an
    # offline self-check, not acceptance evidence.
    os.environ["DATABASE_URL"] = os.environ.get("DATABASE_URL") or ("sqlite:///" + str(Path(stack["workdir"]) / "ops.db"))
    os.environ["GATEWAY_BASE_URL"] = stack["gateway_url"]
    os.environ["REVIEW_QUEUE_BASE_URL"] = stack["queue_url"]
    os.environ["OPS_EGRESS_ACCESS_LOG"] = stack["ops_egress_access"]
    os.environ["OPS_EGRESS_BLOCK_LOG"] = stack["ops_egress_block"]
    os.environ["OPS_ORG_ID"] = "11111111-1111-1111-1111-111111111111"
    os.environ["OPS_SITE_ID"] = "22222222-2222-2222-2222-222222222222"

    app = create_app()
    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="session")
def runtime(stack):
    return stack

