#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
jobs=${JOBS:-4}
for dir in bG bP bM; do
  if [[ -e "$dir" ]]; then echo "Use a fresh build directory. Found $dir" >&2; exit 1; fi
done
cmake -S G -B bG -DCMAKE_BUILD_TYPE=Release
cmake -S G/third_party/m110-modem -B bM -DCMAKE_BUILD_TYPE=Release
cmake -S P/src/appliance-core -B bP -DCMAKE_BUILD_TYPE=Release
cmake --build bG -j "$jobs"
cmake --build bM -j "$jobs" --target m110a_rx modem_tx_wav m110d_tx m110d_rx
cmake --build bP -j "$jobs" --target appliance-core test_core_api test_sis_controller test_core test_s5066 test_route_next test_acp127 test_receipt_back
c++ -O3 -std=c++17 -I G/src G/tests/bench_channel.cpp -o bG/bench_channel
c++ -O3 -std=c++17 -I G/src -I G/third_party/openALE/include G/tests/make_ale_wav.cpp bG/libopenale_rx.a -pthread -o bG/make_ale_wav
