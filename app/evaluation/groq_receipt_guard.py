"""Versioned response identity policy for the Groq verification transport."""

POLICY_VERSION = "groq-receipt-guard-v2"


class ModelIdentityChanged(ValueError):
    """The response did not identify the exact configured model."""


def check_identity(expected_model, returned_model, previous_fingerprint, returned_fingerprint):
    """Require exact model identity and report variation as receipt metadata."""
    if returned_model != expected_model:
        raise ModelIdentityChanged("Groq returned an unexpected model identifier")
    if previous_fingerprint and returned_fingerprint and previous_fingerprint != returned_fingerprint:
        return "backend_fingerprint_changed"
    return None
