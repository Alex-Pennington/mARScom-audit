set -e
cmake -S src -B build/dsp -DMODEM_AIR=ON -DCMAKE_BUILD_TYPE=Release
cmake --build build/dsp -j3 --target appc_tx appc_rx
cmake -S src/third_party/m110-modem -B build/bM -DCMAKE_BUILD_TYPE=Release
cmake --build build/bM -j3 --target m110a_rx modem_tx_wav m110d_tx m110d_rx
mkdir -p build/conformance
g++ -O2 -std=c++17 -o build/conformance/m110d_chan src/third_party/m110-modem/m110d_chan/main.cpp
sha256sum build/dsp/appc_{tx,rx} build/bM/bin/{m110a_rx,modem_tx_wav,m110d_tx,m110d_rx} build/conformance/m110d_chan >binaries.sha256
