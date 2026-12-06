"""Validated, role-separated handoff from portal exports to research review."""

import json
from pathlib import Path

from app.human_portal.interchange import validate_export
from app.human_portal.schema import digest


def stage_handoff(store, source: Path, destination: Path):
    payload = validate_export(store, json.loads(Path(source).read_bytes()))
    if payload["mode"] != "research":
        raise ValueError("Demonstration judgments cannot enter research handoff.")
    result = {"schema": "annotation-portal-handoff-v1", "source_export_sha256": payload["sha256"],
              "session": payload["round"], "student_independent": [], "expert_independent": [],
              "calibration_and_quality_control": [], "withdrawn_excluded": [],
              "adjudication_history": payload["adjudications"]}
    for row in payload["rows"]:
        if row["reviewer_state"] == "withdrawn":
            field = "withdrawn_excluded"
        elif row["quality_control_status"] in ("calibration", "qc"):
            field = "calibration_and_quality_control"
        elif row["qualification_type"] == "expert":
            field = "expert_independent"
        else:
            field = "student_independent"
        result[field].append(row)
    result["sha256"] = digest(result)
    destination = Path(destination).resolve()
    with destination.open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2, ensure_ascii=False, allow_nan=False)
        output.write("\n")
    return destination
