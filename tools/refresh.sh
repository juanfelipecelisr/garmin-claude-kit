#!/bin/sh
# Daily refresh: pull the last 90 days, rebuild the tables and the widget data.
# Run from anywhere; uses GARMIN_DATA_DIR if set, else ./data next to the scripts.
set -e
cd "$(dirname "$0")/.."
python3 garmin_pull.py 90 || echo "pull failed: keeping the data already on disk"
python3 baseline_stats.py > /dev/null
python3 build_widget_data.py
