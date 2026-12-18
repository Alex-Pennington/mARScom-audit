#!/usr/bin/env bash
# Offline correctness checks. Keep them outside timed runs.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -B contracts/test_contracts.py
ctest --test-dir bG --timeout 60 --output-on-failure
ctest --test-dir bP --timeout 150 --output-on-failure \
  -R '^test_(core_api|sis_controller|core|s5066|route_next|acp127|receipt_back)$'
export S5066_NODE="$PWD/bG/s5066-node" S5066_CHANNEL="$PWD/bG/s5066-channel"
python3 -IB G/tests/test_s5066_node.py -v
