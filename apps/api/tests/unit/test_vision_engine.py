"""Unit tests for the pure vision validation, EXIF-strip, and IQA baseline engine."""

import hashlib
import io

import numpy as np
import pytest
from PIL import Image

from app.engines.vision import (
    IQA_BASELINE_ID,
    VisionValidationError,
    analyze_image_bytes,
    assess_image_quality,
    preprocess_and_strip_exif,
    validate_image_bytes,
)


def _make_crisp_cell_image(width: int = 256, height: int = 256) -> Image.Image:
    """Create a deterministic in-memory synthetic cell-like RGB image with crisp edges."""
    yy, xx = np.mgrid[0:height, 0:width]
    cy, cx = height // 2, width // 2
    dist2 = (yy - cy) ** 2 + (xx - cx) ** 2

    # Warm brightfield background (~205) with cell body (~135) and dark textured nucleus (~55).
    arr = np.full((height, width, 3), 205, dtype=np.uint8)
    # Subtle background micro-texture so focus metric reflects crisp optical focus
    grid_tex = (((xx // 4 + yy // 4) % 2) * 18).astype(np.uint8)
    arr[:, :, 0] = np.clip(arr[:, :, 0] - grid_tex, 0, 255)
    arr[:, :, 1] = np.clip(arr[:, :, 1] - grid_tex, 0, 255)

    r_cell = (min(width, height) // 3) ** 2
    r_nuc = (min(width, height) // 6) ** 2
    arr[dist2 <= r_cell] = np.array([150, 115, 175], dtype=np.uint8)
    nuc_mask = dist2 <= r_nuc
    checker = (((xx + yy) % 2) * 45).astype(np.uint8)
    arr[nuc_mask, 0] = 55 + checker[nuc_mask]
    arr[nuc_mask, 1] = 35 + checker[nuc_mask]
    arr[nuc_mask, 2] = 95 + checker[nuc_mask]
    return Image.fromarray(arr, mode="RGB")


def _encode(img: Image.Image, fmt: str = "PNG", **save_kwargs: object) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt, **save_kwargs)  # type: ignore[arg-type]
    return buf.getvalue()


@pytest.mark.parametrize(
    ("fmt", "ext"),
    [("PNG", "cell.png"), ("JPEG", "cell.jpg"), ("WEBP", "cell.webp"), ("BMP", "cell.bmp")],
)
def test_valid_synthetic_formats_pass_validation_and_iqa(fmt: str, ext: str) -> None:
    raw = _encode(_make_crisp_cell_image(256, 256), fmt=fmt)
    out = analyze_image_bytes(raw, filename=ext)

    assert out.baseline_id == IQA_BASELINE_ID
    assert out.image_format == fmt
    assert out.image_sha256 == hashlib.sha256(raw).hexdigest()
    assert out.exif_stripped is True
    assert (out.iqa.width_px, out.iqa.height_px) == (256, 256)
    assert out.iqa.quality_flag == "pass"
    assert out.iqa.issues == ()
    assert out.preprocess.tensor_shape_chw == (3, 224, 224)
    assert out.device_ready.selected_device in ("cuda", "cpu")


@pytest.mark.parametrize(
    ("raw", "filename", "content_type"),
    [
        (b"not an image at all", "fake.png", "image/png"),
        (b"%PDF-1.7\ndisguised pdf", "slide.jpg", "application/pdf"),
        (b"<svg xmlns='http://www.w3.org/2000/svg'></svg>", "vector.svg", "image/svg+xml"),
        (b"MZ\x90\x00executable", "payload.png", "application/octet-stream"),
    ],
)
def test_disguised_files_rejected_with_415(raw: bytes, filename: str, content_type: str) -> None:
    with pytest.raises(VisionValidationError) as exc_info:
        validate_image_bytes(raw, filename=filename, content_type=content_type)
    assert exc_info.value.status_code == 415
    assert exc_info.value.code == "unsupported_media_type"


def test_mismatched_extension_against_magic_bytes_rejected_with_415() -> None:
    jpeg_bytes = _encode(_make_crisp_cell_image(128, 128), fmt="JPEG")
    with pytest.raises(VisionValidationError) as exc_info:
        validate_image_bytes(jpeg_bytes, filename="misnamed.png")
    assert exc_info.value.status_code == 415
    assert "does not match detected JPEG" in exc_info.value.message


def test_oversize_and_empty_and_corrupt_uploads_rejected() -> None:
    with pytest.raises(VisionValidationError) as empty_exc:
        validate_image_bytes(b"", max_upload_mb=1)
    assert empty_exc.value.status_code == 400

    oversize = b"\x89PNG\r\n\x1a\n" + (b"0" * (1024 * 1024 + 10))
    with pytest.raises(VisionValidationError) as big_exc:
        validate_image_bytes(oversize, max_upload_mb=1, filename="huge.png")
    assert big_exc.value.status_code == 413
    assert big_exc.value.code == "payload_too_large"

    corrupt = b"\x89PNG\r\n\x1a\ntruncated_stream"
    with pytest.raises(VisionValidationError) as bad_exc:
        validate_image_bytes(corrupt, filename="corrupt.png")
    assert bad_exc.value.status_code == 400
    assert bad_exc.value.code == "corrupted_image"


def test_exif_metadata_is_detected_and_stripped_from_rgb_buffer() -> None:
    src = _make_crisp_cell_image(256, 256)
    exif = Image.Exif()
    exif[0x010F] = "SyntheticScopeVendor"  # Make
    exif[0x013B] = "SYNTHETIC_AUTHOR_TAG"  # Artist
    jpeg_with_exif = _encode(src, fmt="JPEG", exif=exif.tobytes())

    validated = validate_image_bytes(jpeg_with_exif, filename="tagged.jpg")
    assert validated.had_metadata is True
    assert len(validated.image.getexif()) >= 2

    pre = preprocess_and_strip_exif(validated, jpeg_with_exif)
    assert pre.exif_stripped is True
    assert pre.had_embedded_metadata is True
    assert len(pre.clean_rgb.getexif()) == 0
    assert pre.clean_rgb.info == {}
    assert pre.resized_chw.shape == (3, 224, 224)
    # Original dimensions are preserved on PreprocessedImage even after 224x224 resize prep.
    assert (pre.width_px, pre.height_px) == (256, 256)


def test_blurry_dark_overexposed_and_tiny_images_trigger_iqa_flags() -> None:
    # 1. Tiny resolution (< 64x64) -> reject + low_resolution
    tiny_arr = np.asarray(_make_crisp_cell_image(32, 32), dtype=np.uint8)
    tiny_iqa = assess_image_quality(tiny_arr)
    assert tiny_iqa.quality_flag == "reject"
    assert "low_resolution" in tiny_iqa.issue_codes

    # 2. Intermediate resolution (96x96) crisp image -> warning + low_resolution
    mid_arr = np.asarray(_make_crisp_cell_image(96, 96), dtype=np.uint8)
    mid_iqa = assess_image_quality(mid_arr)
    assert mid_iqa.quality_flag == "warning"
    assert "low_resolution" in mid_iqa.issue_codes

    # 3. Smooth blurry gradient (adequate contrast, near-zero Laplacian variance) -> reject
    gradient = np.tile(np.linspace(60, 190, 256, dtype=np.uint8), (256, 1))
    blurry_rgb = np.stack([gradient, gradient, gradient], axis=-1)
    blurry_iqa = assess_image_quality(blurry_rgb)
    assert blurry_iqa.quality_flag == "reject"
    assert "potential_blur" in blurry_iqa.issue_codes

    # 4. Dark / underexposed image -> reject + underexposed
    dark_rgb = np.full((256, 256, 3), 4, dtype=np.uint8)
    dark_iqa = assess_image_quality(dark_rgb)
    assert dark_iqa.quality_flag == "reject"
    assert "underexposed" in dark_iqa.issue_codes

    # 5. Blown-out overexposed image -> reject + overexposed
    bright_rgb = np.full((256, 256, 3), 253, dtype=np.uint8)
    bright_iqa = assess_image_quality(bright_rgb)
    assert bright_iqa.quality_flag == "reject"
    assert "overexposed" in bright_iqa.issue_codes
