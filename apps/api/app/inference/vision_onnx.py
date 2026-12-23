"""SHA-256 verified ONNX Runtime CPU wrapper for BloodMNIST single-cell classification.

Rules enforced here:
1. Model artifacts are loaded strictly through `ModelRegistry` (fail-closed on missing file,
   path traversal, schema invalidity, or SHA-256 mismatch).
2. PyTorch (`torch`) is never imported here; inference runs strictly on CPU via `onnxruntime`.
3. Accepts only the already EXIF-stripped in-memory `PIL.Image.Image` — never writes raw images.
4. No `app.db`, `sqlalchemy`, or `research` imports.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from threading import Lock
from typing import Any, Literal, Protocol

import numpy as np
import structlog
from PIL import Image

from app.engines.vision.bloodmnist_onnx import (
    BLOODMNIST_CLASSES,
    BLOODMNIST_DEFAULT_TEMPERATURE,
    BLOODMNIST_DEFAULT_VERSION,
    BLOODMNIST_INPUT_SIZE_PX,
    BLOODMNIST_MODEL_ID,
    BLOODMNIST_MODEL_KEY,
    BLOODMNIST_SINGLE_CELL_OOD_WARNING,
    calibrated_softmax,
    prepare_bloodmnist_input,
)
from app.engines.vision.iqa import QualityFlag
from app.inference.base import DISCLAIMER
from app.registry import ModelRegistry

log = structlog.get_logger("vision_onnx")

ClassificationStatus = Literal["completed", "abstained", "model_unavailable"]


class OnnxNodeArgProtocol(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def shape(self) -> Sequence[Any]: ...


class OnnxSessionProtocol(Protocol):
    def get_inputs(self) -> Sequence[OnnxNodeArgProtocol]: ...

    def get_outputs(self) -> Sequence[OnnxNodeArgProtocol]: ...

    def run(
        self,
        output_names: Sequence[str] | None,
        input_feed: Mapping[str, np.ndarray],
    ) -> Sequence[Any]: ...


SessionFactory = Callable[[bytes], OnnxSessionProtocol]


@dataclass(frozen=True)
class ClassProbabilityItem:
    class_key: str
    label: str
    probability: float


@dataclass(frozen=True)
class BloodMnistInferenceResult:
    status: ClassificationStatus
    research_only: Literal[True]
    disclaimer: str
    model_id: str
    model_key: str
    model_version: str
    artifact_sha256: str | None
    sha256_verified: bool
    execution_provider: str | None
    input_resolution_px: tuple[int, int]
    temperature: float | None
    predicted_class: str | None
    predicted_label: str | None
    top_probability: float | None
    probabilities: dict[str, float] | None
    classes: tuple[ClassProbabilityItem, ...]
    unavailable_reason: str | None
    message: str
    ood_warning: str
    model_limitations: tuple[str, ...]


def _build_default_cpu_session(onnx_bytes: bytes) -> OnnxSessionProtocol:
    """Create a deterministic CPU-only ONNX Runtime session from verified in-memory bytes."""
    import onnxruntime as ort

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    session: OnnxSessionProtocol = ort.InferenceSession(
        onnx_bytes,
        sess_options=opts,
        providers=["CPUExecutionProvider"],
    )
    return session


def _extract_temperature(manifest: Mapping[str, Any]) -> float:
    eval_block = manifest.get("evaluation_metrics")
    if isinstance(eval_block, Mapping):
        metrics_block = eval_block.get("metrics")
        if isinstance(metrics_block, Mapping):
            raw_t = metrics_block.get("temperature")
            if isinstance(raw_t, int | float) and float(raw_t) > 0.0:
                return float(raw_t)
    return BLOODMNIST_DEFAULT_TEMPERATURE


def _extract_target_size(session: OnnxSessionProtocol) -> tuple[int, int]:
    inputs = session.get_inputs()
    if inputs:
        shape = inputs[0].shape
        if (
            len(shape) == 4
            and isinstance(shape[2], int)
            and isinstance(shape[3], int)
            and shape[2] > 0
            and shape[3] > 0
        ):
            return (int(shape[3]), int(shape[2]))
    return BLOODMNIST_INPUT_SIZE_PX


def _reason_message(reason: str, model_id: str) -> str:
    messages: dict[str, str] = {
        "artifact_missing": (
            f"Local ONNX weights for '{model_id}' are not present on disk "
            "(gitignored under models/artifacts/); completed deterministic IQA baseline only."
        ),
        "artifact_checksum_mismatch": (
            f"Refused to load '{model_id}': ONNX artifact failed SHA-256 verification "
            "(fail-closed); completed deterministic IQA baseline only."
        ),
        "artifact_path_rejected": (
            f"Refused to load '{model_id}': artifact path rejected by registry confinement rules."
        ),
        "model_not_registered": (
            f"Model '{model_id}' is not registered or failed manifest schema validation."
        ),
        "runtime_unavailable": (
            "onnxruntime is not installed in the active Python environment; "
            "completed deterministic IQA baseline only."
        ),
        "session_load_failed": (
            f"Failed to initialize ONNX Runtime CPU session for '{model_id}'; "
            "completed deterministic IQA baseline only."
        ),
        "inference_failed": (
            f"ONNX Runtime execution failed for '{model_id}'; "
            "completed deterministic IQA baseline only."
        ),
    }
    return messages.get(
        reason,
        f"Model '{model_id}' unavailable ({reason}); completed deterministic IQA baseline only.",
    )


class BloodMnistOnnxEngine:
    """Thread-safe, fail-closed ONNX single-cell classifier backed by `ModelRegistry`."""

    def __init__(self, session_factory: SessionFactory | None = None) -> None:
        self._session_factory: SessionFactory = session_factory or _build_default_cpu_session
        self._lock = Lock()
        self._cached_sessions: dict[tuple[str, str], OnnxSessionProtocol] = {}

    def _unavailable(
        self,
        *,
        model_id: str,
        model_key: str = BLOODMNIST_MODEL_KEY,
        model_version: str = BLOODMNIST_DEFAULT_VERSION,
        reason: str,
    ) -> BloodMnistInferenceResult:
        return BloodMnistInferenceResult(
            status="model_unavailable",
            research_only=True,
            disclaimer=DISCLAIMER,
            model_id=model_id,
            model_key=model_key,
            model_version=model_version,
            artifact_sha256=None,
            sha256_verified=False,
            execution_provider=None,
            input_resolution_px=BLOODMNIST_INPUT_SIZE_PX,
            temperature=None,
            predicted_class=None,
            predicted_label=None,
            top_probability=None,
            probabilities=None,
            classes=(),
            unavailable_reason=reason,
            message=_reason_message(reason, model_id),
            ood_warning=BLOODMNIST_SINGLE_CELL_OOD_WARNING,
            model_limitations=(),
        )

    def _get_verified_session(
        self,
        registry: ModelRegistry,
        model_id: str,
    ) -> tuple[dict[str, Any], OnnxSessionProtocol] | tuple[None, str]:
        with self._lock:
            manifest, current_err = registry.verify_model_current(model_id)
            if manifest is None:
                # Purge any stale cached session for this model_id if file was deleted/tampered.
                stale_keys = [k for k in self._cached_sessions if k[0] == model_id]
                for key in stale_keys:
                    del self._cached_sessions[key]
                return None, current_err or "model_not_registered"

            expected_sha = str(manifest["artifact_sha256"]).lower()
            cache_key = (model_id, expected_sha)
            cached = self._cached_sessions.get(cache_key)
            if cached is not None:
                return manifest, cached

            loaded_manifest, bytes_or_reason = registry.load_verified_artifact_bytes(model_id)
            if loaded_manifest is None or isinstance(bytes_or_reason, str):
                reason_code = (
                    bytes_or_reason if isinstance(bytes_or_reason, str) else "artifact_missing"
                )
                return None, reason_code

            try:
                session = self._session_factory(bytes_or_reason)
            except ImportError:
                log.warning("onnxruntime_not_installed", model_id=model_id)
                return None, "runtime_unavailable"
            except Exception as exc:
                log.error(
                    "onnx_session_init_failed",
                    model_id=model_id,
                    exc_type=type(exc).__name__,
                )
                return None, "session_load_failed"

            self._cached_sessions[cache_key] = session
            return loaded_manifest, session

    def predict_single_cell(
        self,
        clean_rgb: Image.Image,
        *,
        registry: ModelRegistry,
        iqa_quality_flag: QualityFlag,
        model_id: str = BLOODMNIST_MODEL_ID,
    ) -> BloodMnistInferenceResult:
        """Run SHA-256 verified CPU ONNX inference on an in-memory EXIF-stripped RGB image."""
        verified_manifest, session_or_reason = self._get_verified_session(registry, model_id)
        if verified_manifest is None or isinstance(session_or_reason, str):
            reason = (
                session_or_reason
                if isinstance(session_or_reason, str)
                else "model_not_registered"
            )
            return self._unavailable(model_id=model_id, reason=reason)

        session = session_or_reason
        model_key = str(verified_manifest["model_key"])
        model_version = str(verified_manifest["version"])
        artifact_sha256 = str(verified_manifest["artifact_sha256"]).lower()
        temperature = _extract_temperature(verified_manifest)
        raw_limitations = verified_manifest.get("limitations")
        limitations = (
            tuple(str(item) for item in raw_limitations)
            if isinstance(raw_limitations, list)
            else ()
        )
        target_size = _extract_target_size(session)

        if iqa_quality_flag == "reject":
            return BloodMnistInferenceResult(
                status="abstained",
                research_only=True,
                disclaimer=DISCLAIMER,
                model_id=model_id,
                model_key=model_key,
                model_version=model_version,
                artifact_sha256=artifact_sha256,
                sha256_verified=True,
                execution_provider="CPUExecutionProvider",
                input_resolution_px=target_size,
                temperature=temperature,
                predicted_class=None,
                predicted_label=None,
                top_probability=None,
                probabilities=None,
                classes=(),
                unavailable_reason="iqa_rejected",
                message=(
                    "Single-cell classification abstained because deterministic IQA flagged this "
                    "frame as 'reject' (insufficient resolution, focus, or exposure)."
                ),
                ood_warning=BLOODMNIST_SINGLE_CELL_OOD_WARNING,
                model_limitations=limitations,
            )

        try:
            inputs = session.get_inputs()
            outputs = session.get_outputs()
            input_name = str(inputs[0].name) if inputs else "images"
            output_name = str(outputs[0].name) if outputs else "calibrated_logits"
            # Our exported BloodMNIST ONNX graph divides logits by `temperature` in its final `Div`
            # node (`calibrated_logits`). Raw `"logits"` graphs/mocks are scaled here instead.
            already_scaled = output_name == "calibrated_logits"

            batch_tensor = prepare_bloodmnist_input(clean_rgb, target_size=target_size)
            raw_out = session.run([output_name], {input_name: batch_tensor})
            probs = calibrated_softmax(
                np.asarray(raw_out[0], dtype=np.float64),
                temperature=temperature,
                already_temperature_scaled=already_scaled,
            )
        except Exception as exc:
            log.error(
                "onnx_inference_execution_failed",
                model_id=model_id,
                exc_type=type(exc).__name__,
            )
            return self._unavailable(
                model_id=model_id,
                model_key=model_key,
                model_version=model_version,
                reason="inference_failed",
            )

        top_idx = int(np.argmax(probs))
        pred_key, pred_label = BLOODMNIST_CLASSES[top_idx]
        top_prob = round(float(probs[top_idx]), 6)

        prob_dict: dict[str, float] = {}
        class_items: list[ClassProbabilityItem] = []
        for idx, (cls_key, cls_label) in enumerate(BLOODMNIST_CLASSES):
            p_rounded = round(float(probs[idx]), 6)
            prob_dict[cls_key] = p_rounded
            class_items.append(
                ClassProbabilityItem(
                    class_key=cls_key,
                    label=cls_label,
                    probability=p_rounded,
                )
            )

        return BloodMnistInferenceResult(
            status="completed",
            research_only=True,
            disclaimer=DISCLAIMER,
            model_id=model_id,
            model_key=model_key,
            model_version=model_version,
            artifact_sha256=artifact_sha256,
            sha256_verified=True,
            execution_provider="CPUExecutionProvider",
            input_resolution_px=target_size,
            temperature=temperature,
            predicted_class=pred_key,
            predicted_label=pred_label,
            top_probability=top_prob,
            probabilities=prob_dict,
            classes=tuple(class_items),
            unavailable_reason=None,
            message=(
                f"Completed calibrated 8-class BloodMNIST single-cell inference via ONNX Runtime "
                f"(T={temperature})."
            ),
            ood_warning=BLOODMNIST_SINGLE_CELL_OOD_WARNING,
            model_limitations=limitations,
        )
