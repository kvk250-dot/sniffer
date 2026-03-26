# EMR Observability Sniffer

This package runs on the EMR primary node and captures, per EMR step:

- Spark step arguments and `--conf` values
- Cluster Spark defaults and YARN configuration files
- YARN runtime application metrics from the ResourceManager API
- EMR instance fleet configuration
- Cluster metadata that is useful for correlation

Each captured snapshot is written to a DynamoDB table so step executions can be audited later.

## What it does

The sniffer runs as a daemon installed during EMR bootstrap. It polls the EMR control plane, detects running and terminal step transitions, snapshots the active configuration surface for that step, queries YARN ResourceManager for the corresponding Spark application, and inserts records into DynamoDB with these keys:

- `pk = CLUSTER#<cluster-id>`
- `sk = STEP#<step-id>#EVENT#STARTED`
- `sk = STEP#<step-id>#EVENT#FINISHED`

The item contains:

- `normalized_step`
- `spark_job_configuration`
- `spark_yarn_configuration`
- `yarn_runtime_metrics`
- `instance_fleet_configuration`
- `instance_group_configuration`

## YARN runtime metrics

The sniffer calls the local YARN ResourceManager REST API on the EMR primary node and stores application-level runtime data for the Spark app associated with the EMR step. Collected fields include:

- YARN application id and name
- application state and final status
- queue and user
- running container count
- allocated and reserved memory/vcores
- elapsed time
- memory-seconds and vcore-seconds
- preemption counters
- tracking URL
- app attempts

Step-to-YARN mapping is heuristic:

- first preference is a previously discovered YARN application id for the step
- otherwise it matches by Spark application type, EMR step name, Spark `--name` argument, and app start time window

Using a stable Spark app name improves matching accuracy.

## DynamoDB table

Create a table with:

- Partition key: `pk` (String)
- Sort key: `sk` (String)

The EMR EC2 instance profile must allow:

- `elasticmapreduce:DescribeCluster`
- `elasticmapreduce:ListSteps`
- `elasticmapreduce:ListInstanceFleets`
- `elasticmapreduce:ListInstanceGroups`
- `dynamodb:PutItem`

## Bootstrap installation

Upload this repository to S3, then reference the bootstrap script. One simple pattern is:

```bash
aws s3 cp ./ s3://<bucket>/emr-observability-sniffer/ --recursive
```

Bootstrap action:

```bash
#!/bin/bash
set -euo pipefail

aws s3 cp s3://<bucket>/emr-observability-sniffer/ /var/tmp/emr-observability-sniffer/ --recursive
bash /var/tmp/emr-observability-sniffer/scripts/bootstrap-sniffer.sh <dynamodb-table> <region> 30
```

## Notes

- The service is intended to run on the EMR primary node.
- For native `spark-submit` steps, Spark config is extracted from EMR step arguments and local EMR config files.
- The package stores up to two records per EMR step: one `STARTED` event and one `FINISHED` event.
- YARN runtime metrics are application-level metrics from ResourceManager. Stage/task/executor-level Spark metrics still require a Spark listener or event log processing.
