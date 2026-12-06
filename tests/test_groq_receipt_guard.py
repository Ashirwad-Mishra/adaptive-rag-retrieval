"""Regressions for model integrity and nonfatal backend fingerprint variance."""

import unittest

from app.evaluation.groq_receipt_guard import ModelIdentityChanged, check_identity


class GroqReceiptGuardTests(unittest.TestCase):
    model = "openai/gpt-oss-120b"

    def test_fingerprint_change_is_recorded_without_rejecting_the_model(self):
        warning = check_identity(self.model, self.model, "fp_a", "fp_b")
        self.assertEqual(warning, "backend_fingerprint_changed")

    def test_model_change_fails_even_with_matching_fingerprint(self):
        with self.assertRaises(ModelIdentityChanged):
            check_identity(self.model, "openai/gpt-oss-20b", "fp_a", "fp_a")

    def test_missing_model_identity_fails_closed(self):
        with self.assertRaises(ModelIdentityChanged):
            check_identity(self.model, None, "fp_a", "fp_a")

    def test_matching_or_absent_fingerprint_does_not_signal_a_change(self):
        self.assertIsNone(check_identity(self.model, self.model, "fp_a", "fp_a"))
        self.assertIsNone(check_identity(self.model, self.model, "fp_a", None))
