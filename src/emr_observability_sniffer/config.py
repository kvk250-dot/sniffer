from __future__ import annotations

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class SnifferConfig:
    dynamodb_table: str
    region_name: str
    poll_interval_seconds: int = 30
    state_file: str = "/var/lib/emr-observability-sniffer/state.json"
    spark_defaults_path: str = "/etc/spark/conf/spark-defaults.conf"
    yarn_site_path: str = "/etc/hadoop/conf/yarn-site.xml"
    capacity_scheduler_path: str = "/etc/hadoop/conf/capacity-scheduler.xml"
    yarn_env_path: str = "/etc/hadoop/conf/yarn-env.sh"
    yarn_resource_manager_endpoint: str = "http://localhost:8088"
    yarn_app_lookup_window_seconds: int = 900
    master_only: bool = True
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> "SnifferConfig":
        table = os.environ["SNIFFER_DYNAMODB_TABLE"]
        region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "us-east-1"
        return cls(
            dynamodb_table=table,
            region_name=region,
            poll_interval_seconds=int(os.environ.get("SNIFFER_POLL_INTERVAL_SECONDS", "30")),
            state_file=os.environ.get(
                "SNIFFER_STATE_FILE",
                "/var/lib/emr-observability-sniffer/state.json",
            ),
            spark_defaults_path=os.environ.get(
                "SNIFFER_SPARK_DEFAULTS_PATH",
                "/etc/spark/conf/spark-defaults.conf",
            ),
            yarn_site_path=os.environ.get(
                "SNIFFER_YARN_SITE_PATH",
                "/etc/hadoop/conf/yarn-site.xml",
            ),
            capacity_scheduler_path=os.environ.get(
                "SNIFFER_CAPACITY_SCHEDULER_PATH",
                "/etc/hadoop/conf/capacity-scheduler.xml",
            ),
            yarn_env_path=os.environ.get(
                "SNIFFER_YARN_ENV_PATH",
                "/etc/hadoop/conf/yarn-env.sh",
            ),
            yarn_resource_manager_endpoint=os.environ.get(
                "SNIFFER_YARN_RESOURCE_MANAGER_ENDPOINT",
                "http://localhost:8088",
            ),
            yarn_app_lookup_window_seconds=int(
                os.environ.get("SNIFFER_YARN_APP_LOOKUP_WINDOW_SECONDS", "900")
            ),
            master_only=os.environ.get("SNIFFER_MASTER_ONLY", "true").lower() == "true",
            log_level=os.environ.get("SNIFFER_LOG_LEVEL", "INFO"),
        )
