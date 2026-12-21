"""Abstract inference adapter and prediction envelope (no DB / ORM imports allowed here)."""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

EngineName = Literal["hematology", "vision", "multimodal"]

DISCLAIMER = "Research software only. Not for clinical diagnosis, triage, or treatment decisions."


class ModelInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    model_id: str
    model_key: str
    engine: EngineName
    version: str
    status: Literal["experimental", "candidate", "active", "deprecated"]
    artifact_sha256: str


class PredictionEnvelope(BaseModel):
    """Standard inference response. `research_only` can never be False."""

    model_config = ConfigDict(frozen=True)

    request_id: str
    research_only: Literal[True] = True
    disclaimer: str = DISCLAIMER
    engine: EngineName
    status: Literal["completed", "abstained", "failed"]
    model: ModelInfo
    result: dict[str, Any] = Field(default_factory=dict)
    explanation: dict[str, Any] | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class BaseInferenceAdapter(ABC):
    """Contract each engine implements in M2/M3. Adapters never touch the database."""

    engine: ClassVar[EngineName]

    @abstractmethod
    def load(self, model: ModelInfo, device: str) -> None:
        """Load a *verified* artifact (SHA-256 already checked by the registry)."""

    @abstractmethod
    def validate_input(self, payload: Mapping[str, Any]) -> None:
        """Raise ValueError on invalid, unit-less, or out-of-bounds input."""

    @abstractmethod
    def predict(self, payload: Mapping[str, Any], request_id: str) -> PredictionEnvelope:
        """Run deterministic inference and return a PredictionEnvelope."""

    @abstractmethod
    def health(self) -> dict[str, Any]:
        """Report loaded model, device, and verification status."""


def select_device() -> str:
    """Return "cuda" if available, else "cpu". torch is imported lazily."""
    try:
        import torch
    except ImportError:
        return "cpu"
    return "cuda" if torch.cuda.is_available() else "cpu"
