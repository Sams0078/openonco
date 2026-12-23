"""Post-hoc temperature scaling (fitted on validation split only) and Expected Calibration Error."""

import numpy as np
import torch
from torch import nn

MIN_TEMPERATURE = 0.05
MAX_TEMPERATURE = 20.0


def softmax_with_temperature(logits: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    """Numerically stable temperature-scaled softmax over `(N, C)` logits."""
    if temperature <= 0.0:
        raise ValueError("Temperature must be strictly positive.")
    scaled = logits.astype(np.float64) / float(temperature)
    shifted = scaled - np.max(scaled, axis=1, keepdims=True)
    exp_vals = np.exp(shifted)
    probs: np.ndarray = exp_vals / np.sum(exp_vals, axis=1, keepdims=True)
    return probs


def compute_nll(logits: np.ndarray, labels: np.ndarray, temperature: float = 1.0) -> float:
    """Mean negative log-likelihood (cross-entropy) at `temperature`."""
    probs = softmax_with_temperature(logits, temperature)
    y = labels.astype(np.int64).reshape(-1)
    chosen = np.clip(probs[np.arange(len(y)), y], 1e-12, 1.0)
    return float(-np.mean(np.log(chosen)))


def compute_ece(probs: np.ndarray, labels: np.ndarray, n_bins: int = 15) -> float:
    """Expected Calibration Error (ECE) across `n_bins` equal-width confidence bins in [0, 1]."""
    if n_bins < 1:
        raise ValueError("n_bins must be >= 1.")
    if probs.ndim != 2 or len(probs) == 0:
        raise ValueError("probs must be a non-empty (N, C) probability matrix.")

    y = labels.astype(np.int64).reshape(-1)
    confidences = np.max(probs, axis=1)
    predictions = np.argmax(probs, axis=1)
    accuracies = (predictions == y).astype(np.float64)

    bin_boundaries = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    total = float(len(y))

    for bin_idx in range(n_bins):
        low = bin_boundaries[bin_idx]
        high = bin_boundaries[bin_idx + 1]
        if bin_idx == 0:
            in_bin = (confidences >= low) & (confidences <= high)
        else:
            in_bin = (confidences > low) & (confidences <= high)

        count = int(np.sum(in_bin))
        if count > 0:
            avg_conf = float(np.mean(confidences[in_bin]))
            avg_acc = float(np.mean(accuracies[in_bin]))
            ece += (count / total) * abs(avg_acc - avg_conf)

    return float(ece)


def fit_temperature(
    val_logits: np.ndarray,
    val_labels: np.ndarray,
    *,
    max_iter: int = 100,
) -> float:
    """Fit post-hoc scalar temperature `T > 0` minimizing NLL strictly on validation logits."""
    if val_logits.ndim != 2 or len(val_logits) == 0:
        raise ValueError("val_logits must be a non-empty (N, C) array.")

    logits_t = torch.tensor(val_logits, dtype=torch.float32)
    labels_t = torch.tensor(val_labels.astype(np.int64).reshape(-1), dtype=torch.long)

    log_temp = nn.Parameter(torch.zeros(1, dtype=torch.float32))
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.LBFGS([log_temp], lr=0.1, max_iter=max_iter)

    raw_nll = float(criterion(logits_t, labels_t).item())

    def closure() -> torch.Tensor:
        optimizer.zero_grad()
        temp = torch.exp(log_temp).clamp(min=MIN_TEMPERATURE, max=MAX_TEMPERATURE)
        loss: torch.Tensor = criterion(logits_t / temp, labels_t)
        loss.backward()  # type: ignore[no-untyped-call]
        return loss

    optimizer.step(closure)  # type: ignore[no-untyped-call]

    fitted_temp = float(
        torch.exp(log_temp.detach()).clamp(min=MIN_TEMPERATURE, max=MAX_TEMPERATURE).item()
    )
    fitted_nll = compute_nll(val_logits, val_labels, temperature=fitted_temp)

    # Guarantee monotonic validation NLL improvement; fall back to T=1.0 if L-BFGS overshot.
    if not np.isfinite(fitted_nll) or fitted_nll > raw_nll + 1e-7:
        return 1.0
    return round(fitted_temp, 6)
