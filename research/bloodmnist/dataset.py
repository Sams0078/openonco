"""BloodMNIST dataset loader with strict official split hygiene and train-only statistics.

Rules enforced here:
1. Official `train`, `val`, and `test` splits are never merged or reshuffled across boundaries.
2. Per-channel RGB `(mean, std)` and class weights are computed strictly from `train`.
3. Random geometric augmentations apply strictly to `train` (`is_train=True`).
"""

import hashlib
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import torch
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms

from bloodmnist import NUM_CLASSES

SUPPORTED_NATIVE_SIZES: Final[tuple[int, ...]] = (28, 64, 128, 224)
SHA256_CHUNK_BYTES: Final[int] = 1024 * 1024

ZENODO_RECORD_URL: Final[str] = "https://zenodo.org/records/10519652"


def seed_everything(seed: int, deterministic: bool = True) -> None:
    """Seed Python, NumPy, and PyTorch RNGs and configure deterministic CuDNN flags."""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.deterministic = deterministic
    torch.backends.cudnn.benchmark = not deterministic


def _seed_worker(worker_id: int) -> None:
    worker_seed = torch.initial_seed() % (2**32)
    np.random.seed(worker_seed)
    random.seed(worker_seed + worker_id)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(SHA256_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_arrays(*arrays: np.ndarray) -> str:
    digest = hashlib.sha256()
    for arr in arrays:
        contiguous = np.ascontiguousarray(arr)
        digest.update(str(contiguous.shape).encode("utf-8"))
        digest.update(str(contiguous.dtype).encode("utf-8"))
        digest.update(contiguous.tobytes())
    return digest.hexdigest()


def select_native_medmnist_size(target_img_size: int) -> int:
    """Choose the smallest native MedMNIST resolution >= `target_img_size` (max 224)."""
    for native in SUPPORTED_NATIVE_SIZES:
        if native >= target_img_size:
            return native
    return 224


def compute_train_channel_stats(
    train_images_uint8: np.ndarray,
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """Compute per-channel RGB mean and std in [0, 1] strictly from the training split."""
    if train_images_uint8.ndim != 4 or train_images_uint8.shape[-1] != 3:
        raise ValueError(f"Expected (N, H, W, 3) RGB array, got shape {train_images_uint8.shape}.")
    scaled = train_images_uint8.astype(np.float64) / 255.0
    means = scaled.mean(axis=(0, 1, 2))
    stds = np.maximum(scaled.std(axis=(0, 1, 2)), 1e-6)
    return (
        (round(float(means[0]), 6), round(float(means[1]), 6), round(float(means[2]), 6)),
        (round(float(stds[0]), 6), round(float(stds[1]), 6), round(float(stds[2]), 6)),
    )


def compute_class_weights(train_labels: np.ndarray, num_classes: int = NUM_CLASSES) -> torch.Tensor:
    """Compute normalized inverse-frequency class weights strictly from training split labels."""
    counts = np.bincount(train_labels.astype(np.int64), minlength=num_classes)[:num_classes]
    safe_counts = np.maximum(counts, 1).astype(np.float64)
    inv_freq = float(len(train_labels)) / (float(num_classes) * safe_counts)
    normalized = inv_freq / inv_freq.mean()
    return torch.tensor(normalized, dtype=torch.float32)


class BloodMnistSplitDataset(Dataset[tuple[torch.Tensor, int]]):
    """Torch Dataset wrapping a single BloodMNIST split (`train`, `val`, or `test`).

    Outputs `(image_tensor, label)` where `image_tensor` is float32 `(3, img_size, img_size)`
    in `[0.0, 1.0]`. Channel normalization `(x - mean) / std` lives inside the model buffers
    so training, evaluation, and exported ONNX inference share identical normalization.
    """

    def __init__(
        self,
        images_uint8: np.ndarray,
        labels_int: np.ndarray,
        *,
        img_size: int = 64,
        is_train: bool = False,
    ) -> None:
        if images_uint8.ndim != 4 or images_uint8.shape[-1] != 3:
            raise ValueError(f"Expected (N, H, W, 3) uint8 images, got {images_uint8.shape}.")
        if len(images_uint8) != len(labels_int):
            raise ValueError("Image count and label count must match.")

        self.images = images_uint8
        self.labels = labels_int.astype(np.int64).reshape(-1)
        self.img_size = img_size
        self.is_train = is_train

        ops: list[object] = []
        if (images_uint8.shape[1], images_uint8.shape[2]) != (img_size, img_size):
            ops.append(
                transforms.Resize(
                    (img_size, img_size),
                    interpolation=transforms.InterpolationMode.BILINEAR,
                )
            )
        if is_train:
            ops.extend(
                [
                    transforms.RandomHorizontalFlip(p=0.5),
                    transforms.RandomVerticalFlip(p=0.5),
                    transforms.RandomRotation(degrees=15),
                ]
            )
        ops.append(transforms.ToTensor())
        self._transform = transforms.Compose(ops)

    def __len__(self) -> int:
        return int(len(self.labels))

    def __getitem__(self, index: int) -> tuple[torch.Tensor, int]:
        pil_img = Image.fromarray(self.images[index], mode="RGB")
        tensor: torch.Tensor = self._transform(pil_img)
        return tensor, int(self.labels[index])


@dataclass(frozen=True)
class RawSplitArrays:
    images: np.ndarray
    labels: np.ndarray


@dataclass(frozen=True)
class LoadedSplitsMetadata:
    dataset_name: str
    dataset_mode: str  # "official_medmnist" | "synthetic_smoke"
    source_url: str
    license_name: str
    split_id: str
    dataset_sha256: str
    native_size: int
    img_size: int


def _generate_synthetic_split(count: int, img_size: int, seed: int) -> RawSplitArrays:
    """Generate deterministic class-structured synthetic RGB blood-cell tensors for smoke tests."""
    rng = np.random.default_rng(seed)
    images = np.zeros((count, img_size, img_size, 3), dtype=np.uint8)
    labels = np.arange(count, dtype=np.int64) % NUM_CLASSES

    yy, xx = np.mgrid[0:img_size, 0:img_size]
    center = img_size // 2
    dist2 = (yy - center) ** 2 + (xx - center) ** 2

    for i in range(count):
        cls = int(labels[i])
        base_bg = np.array([210, 200, 215], dtype=np.int32)
        noise = rng.integers(-12, 13, size=(img_size, img_size, 3), dtype=np.int32)
        frame = np.clip(base_bg + noise, 0, 255)

        radius = max(4, (img_size // 5) + (cls % 4) * max(1, img_size // 16))
        mask = dist2 <= (radius**2)
        cell_color = np.array(
            [
                60 + (cls * 22) % 160,
                40 + (cls * 31) % 160,
                95 + (cls * 19) % 150,
            ],
            dtype=np.int32,
        )
        frame[mask] = np.clip(cell_color + noise[mask], 0, 255)
        images[i] = frame.astype(np.uint8)

    perm = rng.permutation(count)
    return RawSplitArrays(images=images[perm], labels=labels[perm])


def _load_medmnist_raw_split(
    split: str,
    data_dir: Path,
    native_size: int,
    download: bool,
) -> tuple[RawSplitArrays, Path]:
    import medmnist

    data_dir.mkdir(parents=True, exist_ok=True)
    size_arg: int | None = None if native_size == 28 else native_size
    ds = medmnist.BloodMNIST(
        split=split,
        download=download,
        as_rgb=True,
        root=str(data_dir),
        size=size_arg,
    )
    imgs = np.asarray(ds.imgs, dtype=np.uint8)
    if imgs.ndim == 3:
        imgs = np.stack([imgs, imgs, imgs], axis=-1)
    labels = np.asarray(ds.labels, dtype=np.int64).reshape(-1)

    npz_name = "bloodmnist.npz" if native_size == 28 else f"bloodmnist_{native_size}.npz"
    npz_path = data_dir / npz_name
    return RawSplitArrays(images=imgs, labels=labels), npz_path


def load_raw_splits(
    *,
    splits: tuple[str, ...],
    data_dir: Path,
    img_size: int = 64,
    download: bool = True,
    synthetic: bool = False,
    seed: int = 42,
    max_samples_per_split: int | None = None,
) -> tuple[dict[str, RawSplitArrays], LoadedSplitsMetadata]:
    """Load requested splits (`train`, `val`, and/or `test`) without cross-split contamination."""
    if img_size < 16 or img_size > 512:
        raise ValueError(f"img_size must be in [16, 512], got {img_size}.")

    split_offsets = {"train": 101, "val": 202, "test": 303}
    default_synthetic_counts = {"train": 64, "val": 32, "test": 32}

    if synthetic:
        loaded: dict[str, RawSplitArrays] = {}
        for sp in splits:
            n = max_samples_per_split or default_synthetic_counts[sp]
            loaded[sp] = _generate_synthetic_split(n, img_size, seed + split_offsets[sp])
        digest = sha256_arrays(*(loaded[sp].images for sp in sorted(loaded)))
        meta = LoadedSplitsMetadata(
            dataset_name="BloodMNIST (synthetic smoke fixture)",
            dataset_mode="synthetic_smoke",
            source_url=ZENODO_RECORD_URL,
            license_name="CC BY 4.0 (synthetic smoke fixture)",
            split_id=f"synthetic-seed{seed}-{img_size}px",
            dataset_sha256=digest,
            native_size=img_size,
            img_size=img_size,
        )
        return loaded, meta

    native_size = select_native_medmnist_size(img_size)
    loaded = {}
    npz_file: Path | None = None
    for sp in splits:
        raw, npz_path = _load_medmnist_raw_split(sp, data_dir, native_size, download)
        npz_file = npz_path
        if max_samples_per_split is not None and len(raw.labels) > max_samples_per_split:
            raw = RawSplitArrays(
                images=raw.images[:max_samples_per_split],
                labels=raw.labels[:max_samples_per_split],
            )
        loaded[sp] = raw

    if npz_file is not None and npz_file.is_file():
        digest = sha256_file(npz_file)
    else:
        digest = sha256_arrays(*(loaded[sp].images for sp in sorted(loaded)))

    file_slug = "bloodmnist.npz" if native_size == 28 else f"bloodmnist_{native_size}.npz"
    subset_suffix = f"-subset{max_samples_per_split}" if max_samples_per_split else ""
    meta = LoadedSplitsMetadata(
        dataset_name="BloodMNIST (MedMNIST v2 / Acevedo et al. 2020)",
        dataset_mode="official_medmnist",
        source_url=f"{ZENODO_RECORD_URL}/files/{file_slug}",
        license_name="CC BY 4.0",
        split_id=f"medmnist-v2-official-{native_size}px-to-{img_size}px{subset_suffix}",
        dataset_sha256=digest,
        native_size=native_size,
        img_size=img_size,
    )
    return loaded, meta


def make_dataloader(
    dataset: BloodMnistSplitDataset,
    *,
    batch_size: int,
    shuffle: bool,
    seed: int,
    num_workers: int = 0,
    pin_memory: bool = False,
) -> DataLoader[tuple[torch.Tensor, int]]:
    generator = torch.Generator()
    generator.manual_seed(seed)
    return DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=shuffle,
        num_workers=num_workers,
        pin_memory=pin_memory,
        worker_init_fn=_seed_worker if num_workers > 0 else None,
        generator=generator,
    )
