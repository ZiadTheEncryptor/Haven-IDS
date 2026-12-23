#!/bin/sh
set -eu
sh "$(dirname "$0")/tools/install-handoff.sh"
umask 077
set -C
while IFS= read -r line || [ -n "$line" ]; do
  case "$line" in
    ADMIN_PASSWORD=|VIEWER_PASSWORD=|GRAFANA_PASSWORD=|METRICS_KEY=|MQTT_PASSWORD=) printf '%s%s\n' "$line" "$(openssl rand -hex 24)" ;;
    *) printf '%s\n' "$line" ;;
  esac
done < .env.example > .env
