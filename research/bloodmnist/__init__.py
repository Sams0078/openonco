"""Offline reproducible PyTorch training, calibration, and ONNX export pipeline for BloodMNIST."""

from pathlib import Path
from typing import Final

# research/bloodmnist/__init__.py -> parents: bloodmnist, research, <repo root>
REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
SCHEMA_PATH: Final[Path] = REPO_ROOT / "models" / "manifest.schema.json"
DEFAULT_DATA_DIR: Final[Path] = REPO_ROOT / "data" / "bloodmnist"
DEFAULT_REGISTRY_DIR: Final[Path] = REPO_ROOT / "models" / "registry"
DEFAULT_ARTIFACTS_DIR: Final[Path] = REPO_ROOT / "models" / "artifacts"

NUM_CLASSES: Final[int] = 8

# Canonical short identifiers ordered 0..7 matching MedMNIST v2/v3 BloodMNIST indices.
BLOODMNIST_CLASS_NAMES: Final[tuple[str, ...]] = (
    "basophil",
    "eosinophil",
    "erythroblast",
    "ig",
    "lymphocyte",
    "monocyte",
    "neutrophil",
    "platelet",
)

BLOODMNIST_OFFICIAL_LABELS: Final[dict[int, str]] = {
    0: "basophil",
    1: "eosinophil",
    2: "erythroblast",
    3: "immature granulocytes(myelocytes, metamyelocytes and promyelocytes)",
    4: "lymphocyte",
    5: "monocyte",
    6: "neutrophil",
    7: "platelet",
}
