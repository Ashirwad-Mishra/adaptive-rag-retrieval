import hashlib
import json
from pathlib import Path
import sys

def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def verify_prior():
    root = Path("docs/research-2")
    prior = json.loads((root / "phase-0/preservation-check.json").read_text(encoding="utf-8-sig"))
    results, failures = {}, []
    for category in ("research", "manuscript"):
        count = 0
        for seal in prior[category + "_inventories"]:
            raw = {entry["file"]: entry["observed_sha256"] for entry in seal["non_raw_entries"]}
            inventory = Path(seal["inventory"])
            for line in inventory.read_text(encoding="utf-8-sig").splitlines():
                if not line.strip():
                    continue
                expected, name = line.split(maxsplit=1)
                path = inventory.parent / name.removeprefix("*")
                if not path.is_file() or digest(path) != raw.get(path.as_posix(), expected):
                    failures.append(path.as_posix())
                count += 1
        results[category + "_entries"] = count
    results["failures"] = failures
    results["historical_classifications"] = {key: prior[key] for key in ("research", "manuscript")}
    snapshot = {p.as_posix(): {"sha256": digest(p), "bytes": p.stat().st_size}
                for phase in ("phase-0", "phase-1") for p in sorted((root / phase).rglob("*")) if p.is_file()}
    results["research_2_entry_hashes"] = snapshot
    return results

if __name__ == "__main__":
    target = Path("docs/research-2/phase-2/prior-integrity-v1.json")
    result = verify_prior()
    if target.exists():
        if result != json.loads(target.read_text(encoding="utf-8")):
            sys.exit("Preservation state diverges from Phase 2 entry snapshot")
    elif not result["failures"]:
        with target.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2)
            stream.write("\n")
    print({key: value for key, value in result.items() if key != "research_2_entry_hashes"},
          "Research 2 files:", len(result["research_2_entry_hashes"]))
    sys.exit(bool(result["failures"]))
