"""Check one Phase 3 replay against the original Phase 1 evidence."""
import io
from pathlib import Path
import statistics
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from compare import compare
from report import read, require, verify, verify_link


def run(directory):
    old, new = HERE.parent / "baseline", directory / "repeat"
    a, b = verify(old), verify(new)
    base = read(old / "manifest.json")
    run = read(new / "manifest.json")
    for key in ("payload", "service_fixture", "request_template", "runner"):
        require(run[key] == base[key], f"Changed {key}")
    require(a.keys() == b.keys(), "Scenario matrix differs")
    for key in a:
        def outcomes(rows):
            return [{k: v for k, v in row.items() if k not in ("run_id", "duration_ms")} for row in rows]
        require(outcomes(a[key]) == outcomes(b[key]), f"Outcome drift in {key}")
    require(read(old / "ale.json") == read(new / "ale.json"), "ALE sweep differs")
    result = io.StringIO()
    compare(old, new, result)
    require(result.getvalue() == (directory / "comparison.csv").read_text(), "Stale comparison")
    inputs = read(HERE / "build-inputs.json")
    hashes = [k for child in inputs["children"].values() for k in child["binaries"]]
    all_bins = hashes + inputs["integration"]["binaries"]
    require(len(all_bins) == len(set(all_bins)) and set(all_bins) == set(run["binaries"])
            == set(base["binaries"]), "Unmapped or duplicate binary")
    same = [k for k in hashes if run["binaries"].get(k) == base["binaries"][k]]
    print(f"{len(a)} profiles matched, {len(same)}/{len(hashes)} extracted binary hashes identical")
    if directory.resolve() == HERE:
        require(len(same) == len(hashes), "Published extraction hash mismatch")
    before, after = HERE.parent / "link-series", directory / "link-result"
    for key in ("rate_bps", "delay_ms", "turnaround_ms", "channel_seed", "payload_sha256"):
        require(read(before / "manifest.json")[key] == read(after / "manifest.json")[key], key)
    transfers = [verify_link(before, base), verify_link(after, run)]
    for kind in ("non-arq", "first-arq", "repeat-arq"):
        values = [statistics.median(float(r["indication_ms"]) for r in rows if r["path"] == kind)
                  for rows in transfers]
        print(f"{kind} indication median {values[0]:.3f} -> {values[1]:.3f} ms")


if __name__ == "__main__":
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE)
