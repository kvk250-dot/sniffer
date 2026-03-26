#!/bin/bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "usage: bootstrap-sniffer.sh <dynamodb-table> [region] [poll-interval-seconds]"
  exit 1
fi

TABLE_NAME="$1"
REGION="${2:-}"
POLL_INTERVAL="${3:-30}"
INSTALL_DIR="/opt/emr-observability-sniffer"
SERVICE_FILE="/etc/systemd/system/emr-observability-sniffer.service"

if [[ -z "${REGION}" ]]; then
  TOKEN="$(curl -s -X PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 21600' || true)"
  if [[ -n "${TOKEN}" ]]; then
    REGION="$(curl -s -H "X-aws-ec2-metadata-token: ${TOKEN}" http://169.254.169.254/latest/dynamic/instance-identity/document | python3 -c 'import json,sys; print(json.load(sys.stdin)["region"])')"
  else
    REGION="$(curl -s http://169.254.169.254/latest/dynamic/instance-identity/document | python3 -c 'import json,sys; print(json.load(sys.stdin)["region"])')"
  fi
fi

mkdir -p "${INSTALL_DIR}"
cp -R /var/tmp/emr-observability-sniffer/* "${INSTALL_DIR}/"

python3 -m pip install "${INSTALL_DIR}"

cat > /etc/default/emr-observability-sniffer <<EOF
SNIFFER_DYNAMODB_TABLE=${TABLE_NAME}
AWS_REGION=${REGION}
SNIFFER_POLL_INTERVAL_SECONDS=${POLL_INTERVAL}
EOF

cat > "${SERVICE_FILE}" <<'EOF'
[Unit]
Description=EMR Observability Sniffer
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
EnvironmentFile=/etc/default/emr-observability-sniffer
ExecStart=/usr/bin/python3 -m emr_observability_sniffer.cli run
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable emr-observability-sniffer.service
systemctl restart emr-observability-sniffer.service
