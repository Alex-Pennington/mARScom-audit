"""Verify the Phase 14 software evidence without accessing a station."""
import csv
import json
import math
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent
E = HERE / "evidence"


def table(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def compare(folder):
    current = {(r["scenario"], r["mode"]): r for r in table(E / folder / "comparison.csv")}
    reviews = []
    for gate in table(AUDIT / "phase10/report/measurements.csv"):
        key = gate["scenario"], gate["mode"]
        value = current.get(key, {}).get(gate["metric"])
        if not value:
            continue
        if gate["fail_above_ms"] and float(value) > float(gate["fail_above_ms"]):
            raise ValueError(f"{folder} hard limit exceeded {key} {gate['metric']}")
        if float(value) > float(gate["review_above_ms"]):
            reviews.append("/".join((*key, gate["metric"])))
    print(folder, "timing reviews", reviews)


def verify():
    sys.path.insert(0, str(AUDIT))
    from phase13.verify import series
    for path in ["shared.jsonl", "prior.jsonl"]:
        print(path, "inbox p95", series(E / path, 3))
    first = json.loads((E / "replay/manifest.json").read_text())
    idle = json.loads((E / "idle/manifest.json").read_text())
    if first["binaries"] != idle["binaries"] or first["run_id"] == idle["run_id"]:
        raise ValueError("repeat must have identical binaries and a fresh run ID")
    for folder in ["replay", "idle"]:
        compare(folder)
    baseline = table(AUDIT / "phase13/evidence/native.csv")
    current = table(E / "native.csv")
    if len(current) != 73 or sorted(r["test"] for r in current) != sorted(r["test"] for r in baseline):
        raise ValueError("native test set changed")
    for row in current:
        seconds = float(row["seconds"])
        if row["result"] != "pass" or not math.isfinite(seconds) or seconds <= 0:
            raise ValueError(row["test"])
    key = "bP/appliance-core"
    manifests = [json.loads((p / "replay/manifest.json").read_text())
                 for p in [AUDIT / "phase13/evidence", E]]
    if (manifests[0]["run_id"] == manifests[1]["run_id"] or
            manifests[0]["binaries"][key] == manifests[1]["binaries"][key]):
        raise ValueError("reused Phase 13 run or binary")
    for script, args in [
        ("phase8/check.py", [E / "runs", E / "native.csv"]),
        ("phase13/verify.py", [E / "inbox.jsonl"]),
    ]:
        subprocess.run([sys.executable, "-B", AUDIT / script, *args], check=True)
    print("Phase 14 native, simulated station and inbox evidence passed")


if __name__ == "__main__":
    verify()
