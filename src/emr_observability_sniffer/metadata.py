from __future__ import annotations

import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


TOKEN_URL = "http://169.254.169.254/latest/api/token"
INSTANCE_IDENTITY_URL = "http://169.254.169.254/latest/dynamic/instance-identity/document"
INSTANCE_ID_URL = "http://169.254.169.254/latest/meta-data/instance-id"
INSTANCE_INFO_PATH = Path("/mnt/var/lib/info/instance.json")
JOB_FLOW_PATH = Path("/mnt/var/lib/info/job-flow.json")


def _fetch_token() -> str | None:
    request = Request(
        TOKEN_URL,
        method="PUT",
        headers={"X-aws-ec2-metadata-token-ttl-seconds": "21600"},
    )
    try:
        with urlopen(request, timeout=2) as response:  # noqa: S310 - IMDS endpoint is expected on EC2
            return response.read().decode("utf-8")
    except (HTTPError, URLError, TimeoutError):
        return None


def _read_metadata(url: str) -> str:
    headers = {}
    token = _fetch_token()
    if token:
        headers["X-aws-ec2-metadata-token"] = token
    request = Request(url, headers=headers)
    with urlopen(request, timeout=2) as response:  # noqa: S310 - IMDS endpoint is expected on EC2
        return response.read().decode("utf-8")


def load_instance_identity() -> dict:
    try:
        return json.loads(_read_metadata(INSTANCE_IDENTITY_URL))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
        return {}


def load_instance_id() -> str | None:
    try:
        return _read_metadata(INSTANCE_ID_URL).strip()
    except (HTTPError, URLError, TimeoutError):
        return None


def load_instance_info() -> dict:
    if not INSTANCE_INFO_PATH.exists():
        return {}
    return json.loads(INSTANCE_INFO_PATH.read_text(encoding="utf-8"))


def load_job_flow_info() -> dict:
    if not JOB_FLOW_PATH.exists():
        return {}
    return json.loads(JOB_FLOW_PATH.read_text(encoding="utf-8"))
