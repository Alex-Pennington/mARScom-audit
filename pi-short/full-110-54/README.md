# Pi runner reproducibility on AMD EPYC 9V74

[Modem c2ba4e1](https://github.com/Alex-Pennington/mARScom-modem/commit/c2ba4e16a9952eba8af83f41f15be6d0f5fa3bf2) · [Tyr’s request](https://github.com/Alex-Pennington/mARScom/issues/1#issuecomment-7891686116)

The merge combines 0b815b7 with 0d3a360. The 5/6 resampler and serial IQ checks now pass with their original expected digests. The revision removed the extra 7/3 case from both the digest and live SciPy comparisons. That ratio is outside the Pi workload and is excluded from these results.

| NumPy | AVX-512F | Stored vectors | Targeted tests |
|---|---|---:|---:|
| 2.1.3 | [Enabled](2.1.3-default.txt) | 10/10 | 3/3 |
| 2.1.3 | [Disabled](2.1.3-disabled.txt) | 10/10 | 3/3 |
| 2.3.5 | [Enabled](2.3.5-default.txt) | 10/10 | 3/3 |
| 2.3.5 | [Disabled](2.3.5-disabled.txt) | 10/10 | 3/3 |

Each log starts with the NumPy version, SciPy version and NumPy AVX512F flag. Use Python 3.12.14 and SciPy 1.17.0 with each NumPy version in turn. Run from the pinned modem checkout.

```sh
set -e
for mode in default disabled; do
  unset NPY_DISABLE_CPU_FEATURES
  if [ "$mode" = disabled ]; then export NPY_DISABLE_CPU_FEATURES=AVX512F; fi
  python3 -I conformance/selfcheck.py
  (cd tests && python3 -B -m unittest -v \
    test_conformance_runner.NoScipy.test_resample_poly_equals_the_scipy_outputs \
    test_conformance_runner.Streaming.test_iq_front_end_equals_the_one_pass_form \
    test_conformance_runner.NoScipy.test_resample_poly_equals_scipy_when_scipy_is_there)
done
```

The attached smoke record used an export without Git, an unavailable executable search path, Python with site packages disabled, NumPy 2.1.3 linked under pylib and the seven previously built x86-64 tools. Their sources and binary hashes were unchanged. With the full commit supplied and Git metadata disabled, 110B-C-3200VL-awgn decoded 96,000 bits with zero errors at seeds 1/1. The received digest matched c8880cf. The earlier checker accepted the record with an explicit expected commit. These checks cover the modem only. The replacement ARM64 workload, bundle and board receipts require separate verification.

The [full suite](tests.txt) passed 93/93 with NumPy 2.3.5 and default CPU features. The interrupted-row test emitted a ResourceWarning for an unclosed file. Run from the pinned checkout with CONF_BUILD set to the native build directory.

```sh
python3 -IB -m unittest discover -s tests -p 'test_conformance*.py' -v
```
