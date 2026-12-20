# Combined modem candidate · Local Pi workload checks

[Source](https://github.com/Alex-Pennington/mARScom-modem/tree/b3d937da9f2b02acfc925d122881d8ab3ecbcac1) · [Reviewed workload snapshot](https://github.com/Alex-Pennington/greybeard-pi-cluster/tree/1cacc5746b5d059eff5aaec45d5d065781924315/workloads/mars-suite/modem-110-short) · [Request through Tyr](https://github.com/Alex-Pennington/mARScom/issues/1#issuecomment-7887503210)

These are x86-64 preflight results. No RF, full-length conformance or Pi execution is represented. All attempts use the combined commit, one CPU per task, seeds 1/1 and a 512 MiB guard. Time includes the cost of monitoring on this host. Use [attempts](attempts) for records and process exits. Known-bad acceptance requires an actual decode failure. Passing that channel rejects the precheck.

| Group and row | Duration s | Errors / bits | Peak MiB | Checker |
|---|---:|---:|---:|---|
| Smoke 110B-C-3200VL-awgn | 30 | 0 / 96,000 | 101.6 | accepted |
| Zero 110A-2400L-1fixed | 30 | 0 / 72,000 | 391.9 | accepted |
| Known-bad 110A-2400L-2f-2ms-1hz | 30 | 621 / 72,000 | 395.8 | accepted |
| Short 110A-2400L-2f-2ms-1hz | 60 | 0 / 144,000 | 449.4 | accepted |
| Short 110B-C-9600VL-poor | 300 | 0 / 2,880,000 | 299.6 | accepted |
| Short 110D-C-9600VL-poor | 300 | 0 / 2,880,000 | 299.2 | accepted |
| Known-bad 110A-2400L-2f-2ms-5hz | 30 | 0 / 72,000 | 391.3 | rejected |
| Known-bad 110A-2400L-2f-5ms-1hz | 30 | 0 / 72,000 | 395.4 | rejected |

The reviewed workload's seven row tests and 71 verifier tests passed. These include checking 183 legacy reference records under their own original revision. The combined candidate records use the strict checker with the commit supplied explicitly. To verify an attempt, set JOB to the reviewed workload directory and run from this directory.

```sh
pin=b3d937da9f2b02acfc925d122881d8ab3ecbcac1
group=smoke
row=110B-C-3200VL-awgn
python3 -I "$JOB/verify_task.py" --commit "$pin" --group "$group" --row "$row" \
  --data-seed 1 --chan-seed 1 --attempt-dir "attempts/$group/$row/d1c1/a1"
```

Apply the same command to the remaining rows using their group and row IDs. The final two rejections are expected here. Keep them visible during intake. The runner and checker must agree on any future change to the negative-control SNR.

## Separate impairment experiment

[Diagnostic records](diagnostic) use the same combined commit, 30 seconds and seeds 1/1, with `--precheck known-bad --snr-offset 20`. For these two 30 dB rows the resulting 10 dB SNR produced 3,041 errors for 2 ms / 5 Hz (72 allowed) and 3 for 5 ms / 1 Hz (none allowed), each out of 72,000 bits. Both therefore produced the intended negative response. The reviewed Pi checker requires a 10 dB offset here and must reject these diagnostic attempts. They do not replace the two rejected workload records. Confirm the behavior across architectures and the corresponding B and D rows before adopting any revised control.
