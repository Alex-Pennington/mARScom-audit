# Pi stepped-control review

These tests target the [workload at 1cacc574](https://github.com/Alex-Pennington/greybeard-pi-cluster/tree/1cacc5746b5d059eff5aaec45d5d065781924315/workloads/mars-suite/modem-110-short). They exercise record validation only. They neither run tasks on the cluster nor authorize a dispatch.

## Local integration

The local source tree combined the two commits below. The resulting Git tree was `d4c38a22c91b4a012152b1c85c940a68df739872`. A tree hash is useful for comparing a later merge with the same files. It is not a dispatch pin.

- [Combined receivers and low-memory runner](https://github.com/Alex-Pennington/mARScom-modem/commit/b3d937da9f2b02acfc925d122881d8ab3ecbcac1)
- [Stepped controls, streaming and batch support](https://github.com/Alex-Pennington/mARScom-modem/commit/ee3b5c3ecb8ac11ab63e43c37da07a22689157e5)

All 38 runner tests passed using the earlier native tools after checking that the native sources were unchanged. A fresh x86-64 release build of all seven tools then produced 0 errors in 96,000 bits on the 30 s 110B-C-3200VL-awgn smoke case. The corresponding negative control failed decoding as required at the first step with 62,187 errors. The measured peaks were 107.6 and 121.4 MiB under the 512 MiB guard. These are local checks. No ARM64 measurements are implied.

## Checker tests

From this directory, set JOB to the extracted workload directory at the referenced revision and SRC to the combined modem checkout.

```sh
python3 -IB matrix.py "$JOB" "$SRC"
python3 -IB challenge.py "$JOB"
python3 -IB test_ref.py "$JOB" "$SRC"
```

The first two return a nonzero status on the original checker. The matrix exercises 456 valid cases, including a valid first failure at each of three steps on all 91 rows, plus 455 malformed histories. The original checker rejected all 182 valid late failures. The smaller challenge exercises the checker CLI and also shows that a record can supply a false table SNR.

The third command tests an independent reference for step histories. It substitutes only the synthetic known-bad validation path in the test process. The original verifier handles all other groups. This isolates the step rule from the old fixed-offset rule. The reference checks table SNR, step order, first failure, prior BER bounds and consistency with the final record. A production checker must also verify the complete attempt, identity, receiver state and scoring. This local reference cannot certify the cluster checker.
