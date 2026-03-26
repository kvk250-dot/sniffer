from __future__ import annotations

import logging
import time

from .aws import EmrFacade
from .collectors import build_step_record, collect_local_cluster_configs
from .config import SnifferConfig
from .metadata import load_instance_id, load_instance_identity, load_instance_info, load_job_flow_info
from .state import StateStore
from .yarn import YarnFacade, extract_step_name_hints, normalize_yarn_app_metrics

LOGGER = logging.getLogger(__name__)


def is_master_node() -> bool:
    instance_info = load_instance_info()
    return bool(instance_info.get("isMaster"))


class SnifferService:
    def __init__(self, config: SnifferConfig) -> None:
        self.config = config
        self.aws = EmrFacade(region_name=config.region_name)
        self.yarn = YarnFacade(endpoint=config.yarn_resource_manager_endpoint)
        self.state_store = StateStore(config.state_file)
        identity = load_instance_identity()
        self.instance_id = load_instance_id()
        self.region_name = identity.get("region", config.region_name)
        self.cluster_id = None

    def discover_cluster_id(self) -> str:
        if self.cluster_id:
            return self.cluster_id

        self.cluster_id = load_job_flow_info()["jobFlowId"]
        return self.cluster_id

    def run_forever(self) -> None:
        cluster_id = self.discover_cluster_id()
        LOGGER.info("Starting EMR observability sniffer for cluster %s", cluster_id)

        while True:
            try:
                self.run_once(cluster_id)
            except Exception:  # noqa: BLE001
                LOGGER.exception("Failed sniffer iteration for cluster %s", cluster_id)
            time.sleep(self.config.poll_interval_seconds)

    def run_once(self, cluster_id: str) -> None:
        cluster = self.aws.describe_cluster(cluster_id)
        if self.config.master_only and not is_master_node():
            LOGGER.info("Skipping collection on non-master node")
            return

        state = self.state_store.load()
        processed_events = state.setdefault("processed_events", {})
        step_apps = state.setdefault("step_apps", {})
        local_cluster_configs = collect_local_cluster_configs(self.config)
        fleet_config = self.aws.list_instance_fleets(cluster_id) if cluster.get("InstanceCollectionType") == "INSTANCE_FLEET" else []
        instance_groups = self.aws.list_instance_groups(cluster_id) if cluster.get("InstanceCollectionType") == "INSTANCE_GROUP" else []
        steps = self.aws.list_steps(cluster_id)

        for step in steps:
            step_id = step["Id"]
            step_state = step.get("Status", {}).get("State")
            event_type = self._resolve_event_type(step_state)
            if not event_type:
                continue

            event_key = f"{step_id}:{event_type}"
            if processed_events.get(event_key):
                continue

            known_application_id = step_apps.get(step_id)
            step_name_hints = extract_step_name_hints(step)
            yarn_app = self.yarn.discover_step_app(
                step=step,
                known_application_id=known_application_id,
                step_name_hints=step_name_hints,
                window_seconds=self.config.yarn_app_lookup_window_seconds,
            )
            if yarn_app:
                step_apps[step_id] = yarn_app["id"]
                attempts = self.yarn.get_app_attempts(yarn_app["id"])
                yarn_runtime_metrics = normalize_yarn_app_metrics(yarn_app, attempts)
            else:
                yarn_runtime_metrics = None

            record = build_step_record(
                cluster_id=cluster_id,
                cluster_description=cluster,
                step=step,
                event_type=event_type,
                fleet_config=fleet_config,
                instance_groups=instance_groups,
                local_cluster_configs=local_cluster_configs,
                yarn_runtime_metrics=yarn_runtime_metrics,
            )
            self.aws.put_item(self.config.dynamodb_table, record)
            processed_events[event_key] = {
                "step_state": step_state,
                "captured_at": record["captured_at"],
                "dynamodb_sk": record["sk"],
            }

        self.state_store.save(state)

    @staticmethod
    def _resolve_event_type(step_state: str | None) -> str | None:
        if step_state == "RUNNING":
            return "STARTED"
        if step_state in {"COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED"}:
            return "FINISHED"
        return None
