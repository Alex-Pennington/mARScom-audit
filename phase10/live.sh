#!/bin/bash
# Run inside a new verified Phase 9 workspace with the Phase 10 Audit checkout.
set -euo pipefail
: "${GALE_CHROME:?set GALE_CHROME to Chromium}"
export GALE_CHROME OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
jobs=${JOBS:-2}
audit=mARScom-audit
runner=$audit/phase10
out=$PWD/evidence
mkdir "$out" junit
build_release() {
    local source=$1 dest=$2
    shift 2
    cmake -S "$source" -B "$dest" -DCMAKE_BUILD_TYPE=Release "$@"
    cmake --build "$dest" -j "$jobs"
}
build_release P/src/appliance-core bP
build_release mARScom-link bG
build_release mARScom-station station-build -DGALE_REPLAY_ONLY=ON
cmake -S greybeard-ale-public -B ref-build -DCMAKE_BUILD_TYPE=Release -DGALE_REPLAY_ONLY=ON
cmake --build ref-build -j "$jobs" --target ale-scan ale-engine
build_release mARScom-modem dsp
modem=$PWD/mARScom-modem/third_party/m110-modem
cmake -S "$modem" -B bM -DCMAKE_BUILD_TYPE=Release
cmake --build bM -j "$jobs" --target m110a_rx m110a_tx modem_tx_wav m110d_tx m110d_rx \
    m110_lan test_appa_proto test_appd_preamble test_modem_tx
M110A_BUILD="$PWD/bM" M110A_JOBS="$jobs" bash mARScom-modem/tools/m110a_tx/build.sh "$modem" "$PWD/bin"
ln -s ../bM/bin/m110_lan bin/m110_lan
for exe in s5066-node s5066-channel ale-link; do ln -s "../bG/$exe" bin/; done
for exe in bench_channel appc_tx appc_rx; do ln -s "../dsp/$exe" bG/; done
(cd mARScom-web && npm ci --no-audit --no-fund && npm run build && cd dist && sha256sum -c ../verification/assets.sha256)

suite() {
    local name=$1 target=$2
    shift 2
    ctest --test-dir "$target" --output-on-failure --no-tests=error --output-junit "$PWD/junit/$name.xml" "$@"
}
suite native bP -j 2
suite dsp dsp
suite bM bM -R '^(test_appa_proto|test_appd_preamble|test_modem_tx)$'
suite bG bG
suite build station-build
python3 -B "$runner/native.py" junit "$out/native.csv"
python3 -B "$audit/phase9/queue_test.py" .
python3 -B mARScom-apps/verification/workflows.py . "$audit" > workflows.json
cmp workflows.json mARScom-apps/verification/workflows.json
python3 -IB mARScom-station/verification/replay.py ref-build station-build \
    bG/make_ale_wav mARScom-modem/tests/make_iq.py > "$out/station.json"

# The historical harness requires clean Phase 1 fixtures. Link only built executables
# from this release. Keep the current contracts in the parent for verification.
mkdir lab
ln -s ../greybeard-ale-public lab/G
ln -s ../phoenix_nest_mars lab/P
git clone -q --no-checkout mARScom-contracts lab/contracts
git -C lab/contracts remote remove origin
git -C lab/contracts checkout -q --detach effe483367bea0bcb7e43208eca92d50540f915d
for dir in bP bM bG; do ln -s "../$dir" lab/; done
mkdir lab/audit
cp "$audit"/*.py "$audit"/*.json "$audit/build.sh" lab/audit/
python3 -B lab/audit/run.py "$out/repeat"
python3 -B lab/audit/report.py "$out/repeat"
python3 -B lab/audit/transfer.py "$out/link-result"
python3 -B "$runner/apps.py" . mARScom-apps/verification/workflows.json > "$out/apps.csv"
python3 -B "$runner/voice.py" mARScom-apps/voice > "$out/voice.csv"
python3 -B "$runner/suite_time.py" pair/G ale_rlsu > "$out/rlsu.txt"
python3 -B "$runner/suite_time.py" pair/G radio_head > "$out/head.txt"
python3 -B "$audit/compare.py" "$audit/baseline" "$out/repeat" > "$out/comparison.csv"

browser() {
    python3 -B mARScom-web/verification/browser.py bP/appliance-core \
        P/src/appliance-core/tests/fixtures/services "$@"
}
browser roundtrip --grep 'round trip both ways'
browser pair --grep 'no controller blocks'
for mode in pair relay traffic; do
    python3 -IB "$audit/phase8/stand.py" pair/G bP/appliance-core bin mARScom-web "private/$mode" "$mode"
done
python3 -B "$audit/phase8/check.py" private mARScom-apps/verification/native.csv mARScom-web/test-results/pair/report.json
(cd private && mkdir "$out/runs" && cp --parents browser.json {pair,relay,traffic}/summary.json "$out/runs/")
