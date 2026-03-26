from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any

from .config import SnifferConfig
from .parsers import parse_hadoop_xml, parse_properties_file, parse_shell_env

LOGGER = logging.getLogger(__name__)


def collect_local_cluster_configs(config: SnifferConfig) -> dict[str, Any]:
    return {
        "spark_defaults": parse_properties_file(config.spark_defaults_path),
        "yarn_site": parse_hadoop_xml(config.yarn_site_path),
        "capacity_scheduler": parse_hadoop_xml(config.capacity_scheduler_path),
        "yarn_env": parse_shell_env(config.yarn_env_path),
    }


def extract_step_spark_conf(step: dict[str, Any]) -> dict[str, Any]:
    args = step.get("Config", {}).get("Args", [])
    conf: dict[str, Any] = {"arguments": args, "spark_conf": {}, "classified_args": {}}
    idx = 0
    while idx < len(args):
        arg = args[idx]
        next_value = args[idx + 1] if idx + 1 < len(args) else None
        if arg == "--conf" and next_value:
            key, _, value = next_value.partition("=")
            conf["spark_conf"][key] = value
            idx += 2
            continue
        if arg.startswith("--conf="):
            key, _, value = arg[len("--conf=") :].partition("=")
            conf["spark_conf"][key] = value
            idx += 1
            continue
        if arg.startswith("--"):
            if next_value and not next_value.startswith("--"):
                conf["classified_args"][arg.lstrip("-")] = next_value
                idx += 2
                continue
            conf["classified_args"][arg.lstrip("-")] = True
        idx += 1
    return conf


def serialize_datetime(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    return str(value)


def normalize_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): normalize_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [normalize_value(item) for item in value]
    if isinstance(value, tuple):
        return [normalize_value(item) for item in value]
    if isinstance(value, datetime):
        return serialize_datetime(value)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def normalize_step(step: dict[str, Any]) -> dict[str, Any]:
    status = step.get("Status", {})
    timeline = status.get("Timeline", {})
    return {
        "id": step.get("Id"),
        "name": step.get("Name"),
        "action_on_failure": step.get("ActionOnFailure"),
        "jar_step": normalize_value(step.get("Config", {})),
        "state": status.get("State"),
        "state_change_reason": normalize_value(status.get("StateChangeReason", {})),
        "execution_role_arn": step.get("ExecutionRoleArn"),
        "creation_datetime": serialize_datetime(timeline.get("CreationDateTime")),
        "start_datetime": serialize_datetime(timeline.get("StartDateTime")),
        "end_datetime": serialize_datetime(timeline.get("EndDateTime")),
    }


def build_step_record(
    cluster_id: str,
    cluster_description: dict[str, Any],
    step: dict[str, Any],
    event_type: str,
    fleet_config: list[dict[str, Any]],
    instance_groups: list[dict[str, Any]],
    local_cluster_configs: dict[str, Any],
    yarn_runtime_metrics: dict[str, Any] | None,
) -> dict[str, Any]:
    normalized = normalize_step(step)
    spark_job_config = extract_step_spark_conf(step)
    release_label = cluster_description.get("ReleaseLabel")
    applications = cluster_description.get("Applications", [])
    tags = cluster_description.get("Tags", [])
    now = datetime.now(timezone.utc).isoformat()

    return normalize_value({
        "pk": f"CLUSTER#{cluster_id}",
        "sk": f"STEP#{normalized['id']}#EVENT#{event_type}",
        "cluster_id": cluster_id,
        "step_id": normalized["id"],
        "step_name": normalized["name"],
        "step_state": normalized["state"],
        "event_type": event_type,
        "captured_at": now,
        "release_label": release_label,
        "cluster_name": cluster_description.get("Name"),
        "cluster_log_uri": cluster_description.get("LogUri"),
        "normalized_step": normalized,
        "spark_job_configuration": spark_job_config,
        "spark_yarn_configuration": local_cluster_configs,
        "yarn_runtime_metrics": yarn_runtime_metrics,
        "instance_fleet_configuration": fleet_config,
        "instance_group_configuration": instance_groups,
        "cluster_applications": applications,
        "cluster_tags": tags,
    })


def dump_record(record: dict[str, Any], output_path: str) -> None:
    Path(output_path).write_text(json.dumps(record, indent=2, sort_keys=True), encoding="utf-8")
    LOGGER.info("Wrote debug record to %s", output_path)
