import os


def env(name: str, default: str | None = None) -> str:
    v = os.environ.get(name, default)
    if v is None:
        raise RuntimeError(f"missing required environment variable: {name}")
    return v


class Settings:
    def __init__(self) -> None:
        self.database_url = os.environ.get("DATABASE_URL", "sqlite:///./ops_assist.db")
        self.gateway_base_url = env("GATEWAY_BASE_URL")
        self.review_queue_base_url = env("REVIEW_QUEUE_BASE_URL")
        self.egress_access_log = os.environ.get("OPS_EGRESS_ACCESS_LOG", "egress_access.jsonl")
        self.egress_block_log = os.environ.get("OPS_EGRESS_BLOCK_LOG", "egress_block.log")
        self.org_id = os.environ.get("OPS_ORG_ID", "00000000-0000-0000-0000-000000000001")
        self.site_id = os.environ.get("OPS_SITE_ID", "00000000-0000-0000-0000-000000000002")

