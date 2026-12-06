"""Read and write the router's versioned feature dataset format."""

import json
from hashlib import sha256
from pathlib import Path

from app.adaptive.features import FEATURE_NAMES, FEATURE_SCHEMA_VERSION

LEGACY_FEATURE_PATH = Path("data/evaluation/feature_dataset.json")
LEGACY_BASELINE_SHA256 = (
    "9238570397cb628031ddee479fc0c758a999cf613bcdafb1f2372be173877605"
)


def require_schema_version(version: object) -> None:
    if type(version) is not int or version != FEATURE_SCHEMA_VERSION:
        raise ValueError(
            f"Unsupported feature schema version {version!r}; "
            f"expected {FEATURE_SCHEMA_VERSION}"
        )


def feature_dataset(rows: list[dict]) -> dict:
    """Wrap rows with the schema version and their canonical feature order."""
    return {
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "feature_names": list(FEATURE_NAMES),
        "rows": rows,
    }


def load_feature_dataset(path: Path) -> dict:
    """Accept schema v1 or the exact audited, pre-versioning baseline file."""
    raw = path.read_bytes()
    payload = json.loads(raw)
    if isinstance(payload, list):
        if sha256(raw).hexdigest() != LEGACY_BASELINE_SHA256:
            raise ValueError(
                "Unversioned feature dataset does not match the audited baseline"
            )
        return feature_dataset(payload)

    if not isinstance(payload, dict):
        raise ValueError("Feature dataset must be an object with schema metadata")
    require_schema_version(payload.get("feature_schema_version"))
    if payload.get("feature_names") != list(FEATURE_NAMES):
        raise ValueError("Feature dataset does not declare the canonical feature order")
    if not isinstance(payload.get("rows"), list):
        raise ValueError("Feature dataset rows must be a list")
    return payload
