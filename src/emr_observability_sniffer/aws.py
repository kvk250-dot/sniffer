from __future__ import annotations

import logging
from typing import Any

import boto3
from botocore.config import Config as BotoConfig

LOGGER = logging.getLogger(__name__)


class EmrFacade:
    def __init__(self, region_name: str) -> None:
        client_config = BotoConfig(retries={"max_attempts": 10, "mode": "standard"})
        self.emr = boto3.client("emr", region_name=region_name, config=client_config)
        self.dynamodb = boto3.resource("dynamodb", region_name=region_name, config=client_config)

    def describe_cluster(self, cluster_id: str) -> dict[str, Any]:
        response = self.emr.describe_cluster(ClusterId=cluster_id)
        return response["Cluster"]

    def list_steps(self, cluster_id: str) -> list[dict[str, Any]]:
        paginator = self.emr.get_paginator("list_steps")
        items: list[dict[str, Any]] = []
        for page in paginator.paginate(ClusterId=cluster_id):
            items.extend(page.get("Steps", []))
        return items

    def list_instance_fleets(self, cluster_id: str) -> list[dict[str, Any]]:
        paginator = self.emr.get_paginator("list_instance_fleets")
        items: list[dict[str, Any]] = []
        for page in paginator.paginate(ClusterId=cluster_id):
            items.extend(page.get("InstanceFleets", []))
        return items

    def list_instance_groups(self, cluster_id: str) -> list[dict[str, Any]]:
        paginator = self.emr.get_paginator("list_instance_groups")
        items: list[dict[str, Any]] = []
        for page in paginator.paginate(ClusterId=cluster_id):
            items.extend(page.get("InstanceGroups", []))
        return items

    def put_item(self, table_name: str, item: dict[str, Any]) -> None:
        table = self.dynamodb.Table(table_name)
        table.put_item(Item=item)
        LOGGER.info("Persisted step %s to DynamoDB table %s", item.get("step_id"), table_name)
