"""Verify frozen input preparation and structured-judgment admission offline."""

import unittest

from jsonschema import Draft202012Validator

from app.benchmark_data.schema import read_json
from app.evaluation.local_pilot_semantics import PACKAGE, compact, prepare, verify_judgment


class LocalPilotSemanticsTest(unittest.TestCase):
    def test_frozen_units_and_repeats_are_blinded_and_fit(self):
        config = read_json(PACKAGE / "semantic-judge-config.json")
        prepared, mapping, _ = prepare(config)
        self.assertEqual(len(mapping), 20)
        primary = {r["message"]["unit_key"]: r["message"] for r in prepared["slots"] if r["slot"].endswith("/1")}
        repeats = [r for r in prepared["slots"] if r["slot"].endswith("/2")]
        self.assertEqual(len(primary), 20)
        self.assertEqual(len(repeats), 5)
        for r in repeats:
            self.assertEqual(r["message"], primary[r["message"]["unit_key"]])
        for message in primary.values():
            self.assertNotIn("system", message)
            self.assertNotIn("question_id", message)
            for passage in message["evidence"]:
                self.assertEqual(set(passage), {"evidence_id", "text", "source", "page"})
            bound = len(prepared["system"].encode()) + len(compact(message).encode()) + 256
            self.assertLessEqual(bound + config["runtime"]["options"]["num_predict"], 16384)

    def test_cited_evidence_must_match_claim_and_applicable_fields(self):
        validator = Draft202012Validator(read_json(PACKAGE / "semantic-output.schema.json"))
        message = {"unit_key": "fixture", "unit_type": "answer_or_abstention",
                   "output": {"status": "answered", "claims": [{"claim_id": "C1", "evidence_ids": ["e1"]}]},
                   "evidence": [{"evidence_id": "e1"}, {"evidence_id": "e2"}]}

        def item(label, ids=()):
            return {"label": label, "rationale": "Fixture.", "evidence_ids": list(ids)}

        result = {"unit_key": "fixture", "facts": [], "correctness": item("uncertain"),
                  "completeness": item("not_applicable"), "sufficiency": item("uncertain"),
                  "assessment_rationale": item("not_applicable"), "abstention": item("not_applicable"),
                  "reference_conflict": {"present": "uncertain", "rationale": "Fixture.", "evidence_ids": []},
                  "claims": [{"claim_id": "C1", "faithfulness": item("entailed", ["e2"]),
                              "citation_entailment": item("entailed", ["e1"])}]}
        verify_judgment(result, message, validator)
        result["claims"][0]["citation_entailment"]["evidence_ids"] = ["e2"]
        with self.assertRaises(ValueError):
            verify_judgment(result, message, validator)
