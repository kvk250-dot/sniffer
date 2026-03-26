from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from typing import Any
from urllib.parse import urlencode
from urllib.request import urlopen

LOGGER = logging.getLogger(__name__)


def _to_epoch_millis(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


class YarnFacade:
    def __init__(self, endpoint: str) -> None:
        self.endpoint = endpoint.rstrip("/")

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        query = f"?{urlencode(params)}" if params else ""
        url = f"{self.endpoint}{path}{query}"
        with urlopen(url, timeout=5) as response:  # noqa: S310 - expected local RM endpoint on EMR
            return json.loads(response.read().decode("utf-8"))

    def list_apps(self, states: list[str] | None = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if states:
            params["states"] = ",".join(states)
        payload = self._get("/ws/v1/cluster/apps", params=params)
        return payload.get("apps", {}).get("app", []) or []

    def get_app(self, application_id: str) -> dict[str, Any] | None:
        payload = self._get(f"/ws/v1/cluster/apps/{application_id}")
        return payload.get("app")

    def get_app_attempts(self, application_id: str) -> list[dict[str, Any]]:
        payload = self._get(f"/ws/v1/cluster/apps/{application_id}/appattempts")
        return payload.get("appAttempts", {}).get("appAttempt", []) or []

    def discover_step_app(
        self,
        step: dict[str, Any],
        known_application_id: str | None,
        step_name_hints: list[str],
        window_seconds: int,
    ) -> dict[str, Any] | None:
        if known_application_id:
            return self.get_app(known_application_id)

        step_start = step.get("Status", {}).get("Timeline", {}).get("StartDateTime")
        step_start_ms = _to_epoch_millis(step_start.astimezone(timezone.utc).isoformat()) if step_start else None
        lower_bound = (step_start_ms - window_seconds * 1000) if step_start_ms else None

        candidates = []
        for app in self.list_apps(states=["NEW", "NEW_SAVING", "SUBMITTED", "ACCEPTED", "RUNNING", "FINISHED", "FAILED", "KILLED"]):
            app_type = str(app.get("applicationType", "")).upper()
            if app_type and app_type != "SPARK":
                continue

            started_time = app.get("startedTime")
            if lower_bound and isinstance(started_time, int) and started_time < lower_bound:
                continue

            app_name = str(app.get("name", "")).lower()
            if step_name_hints and not any(hint in app_name for hint in step_name_hints):
                continue
            candidates.append(app)

        if not candidates:
            return None

        candidates.sort(key=lambda item: item.get("startedTime", 0), reverse=True)
        return candidates[0]


def extract_step_name_hints(step: dict[str, Any]) -> list[str]:
    hints = []
    step_name = str(step.get("Name", "")).strip().lower()
    if step_name:
        hints.append(step_name)

    args = step.get("Config", {}).get("Args", []) or []
    for index, arg in enumerate(args):
        if arg == "--name" and index + 1 < len(args):
            hints.append(str(args[index + 1]).strip().lower())
        elif isinstance(arg, str) and arg.startswith("--name="):
            hints.append(arg.split("=", 1)[1].strip().lower())
    return [hint for hint in hints if hint]


def normalize_yarn_app_metrics(app: dict[str, Any] | None, attempts: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    if not app:
        return None

    return {
        "application_id": app.get("id"),
        "name": app.get("name"),
        "application_type": app.get("applicationType"),
        "user": app.get("user"),
        "queue": app.get("queue"),
        "state": app.get("state"),
        "final_status": app.get("finalStatus"),
        "progress": app.get("progress"),
        "tracking_url": app.get("trackingUrl"),
        "am_container_logs": app.get("amContainerLogs"),
        "started_time": app.get("startedTime"),
        "finished_time": app.get("finishedTime"),
        "elapsed_time": app.get("elapsedTime"),
        "running_containers": app.get("runningContainers"),
        "allocated_mb": app.get("allocatedMB"),
        "allocated_vcores": app.get("allocatedVCores"),
        "reserved_mb": app.get("reservedMB"),
        "reserved_vcores": app.get("reservedVCores"),
        "memory_seconds": app.get("memorySeconds"),
        "vcore_seconds": app.get("vcoreSeconds"),
        "preempted_resource_mb": app.get("preemptedResourceMB"),
        "preempted_resource_vcores": app.get("preemptedResourceVCores"),
        "num_non_am_container_preempted": app.get("numNonAMContainerPreempted"),
        "num_am_container_preempted": app.get("numAMContainerPreempted"),
        "log_aggregation_status": app.get("logAggregationStatus"),
        "unmanaged_application": app.get("unmanagedApplication"),
        "attempts": attempts or [],
        "captured_at": datetime.now(timezone.utc).isoformat(),
    }
