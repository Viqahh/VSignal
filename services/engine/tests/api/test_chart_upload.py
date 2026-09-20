"""Fully offline unit tests for `app.api.chart_upload`'s bounded
streaming/MIME/signature validation — exercised directly against a
Starlette `Request` built from an ASGI receive callable, without going
through the full FastAPI chart-review route."""

from __future__ import annotations

import pytest
from starlette.requests import Request

from app.api.chart_upload import (
    EmptyImage,
    ImageTooLarge,
    InvalidContentLength,
    InvalidImageContent,
    UnsupportedImageMediaType,
    normalize_chart_mime_type,
    read_bounded_chart_image,
    validate_chart_image_signature,
)
from app.chart_review.image import MAX_CHART_IMAGE_BYTES

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_JPEG_SIGNATURE = b"\xff\xd8\xff"
_WEBP_HEADER = b"RIFF\x00\x00\x00\x00WEBP"


def _make_request(*, body: bytes, headers: dict[str, str] | None = None) -> Request:
    header_list = [
        (k.lower().encode(), v.encode()) for k, v in (headers or {}).items()
    ]
    scope = {"type": "http", "headers": header_list}
    sent = False

    async def receive():
        nonlocal sent
        if sent:
            return {"type": "http.disconnect"}
        sent = True
        return {"type": "http.request", "body": body, "more_body": False}

    return Request(scope, receive)


def _make_chunked_request(*, chunks: list[bytes], headers: dict[str, str] | None = None) -> Request:
    header_list = [
        (k.lower().encode(), v.encode()) for k, v in (headers or {}).items()
    ]
    scope = {"type": "http", "headers": header_list}
    remaining = list(chunks)

    async def receive():
        if not remaining:
            return {"type": "http.disconnect"}
        chunk = remaining.pop(0)
        return {"type": "http.request", "body": chunk, "more_body": bool(remaining)}

    return Request(scope, receive)


# --- MIME normalization ----------------------------------------------------


def test_valid_png_mime_accepted():
    assert normalize_chart_mime_type("image/png") == "image/png"


def test_mime_with_parameters_normalizes():
    assert normalize_chart_mime_type("image/png; charset=binary") == "image/png"


def test_mime_uppercase_normalizes():
    assert normalize_chart_mime_type("IMAGE/PNG") == "image/png"


def test_mime_surrounding_whitespace_normalizes():
    assert normalize_chart_mime_type("  image/jpeg  ") == "image/jpeg"


def test_missing_mime_rejected():
    with pytest.raises(UnsupportedImageMediaType):
        normalize_chart_mime_type(None)


def test_unsupported_mime_rejected():
    with pytest.raises(UnsupportedImageMediaType):
        normalize_chart_mime_type("application/pdf")


def test_malicious_mime_marker_never_echoed():
    secret_marker = "sk-malicious-mime-marker-777"
    with pytest.raises(UnsupportedImageMediaType) as excinfo:
        normalize_chart_mime_type(f"application/{secret_marker}")
    assert secret_marker not in str(excinfo.value)


# --- empty / size -----------------------------------------------------------


@pytest.mark.anyio
async def test_zero_byte_body_rejected_as_empty_image():
    request = _make_request(body=b"")
    with pytest.raises(EmptyImage):
        await read_bounded_chart_image(request)


@pytest.mark.anyio
async def test_exactly_max_bytes_accepted():
    data = _PNG_SIGNATURE + b"\x00" * (MAX_CHART_IMAGE_BYTES - len(_PNG_SIGNATURE))
    assert len(data) == MAX_CHART_IMAGE_BYTES
    request = _make_request(body=data)
    result = await read_bounded_chart_image(request)
    assert len(result) == MAX_CHART_IMAGE_BYTES


@pytest.mark.anyio
async def test_max_plus_one_byte_rejected_413():
    data = b"\x00" * (MAX_CHART_IMAGE_BYTES + 1)
    request = _make_request(body=data)
    with pytest.raises(ImageTooLarge):
        await read_bounded_chart_image(request)


@pytest.mark.anyio
async def test_stream_counter_catches_oversized_body_even_without_content_length():
    """No `Content-Length` header at all -- the streaming byte counter
    remains the sole enforcement and still rejects an oversized body."""
    chunk_size = 1024
    n_chunks = (MAX_CHART_IMAGE_BYTES // chunk_size) + 10
    chunks = [b"\x00" * chunk_size for _ in range(n_chunks)]
    request = _make_chunked_request(chunks=chunks)
    with pytest.raises(ImageTooLarge):
        await read_bounded_chart_image(request)


@pytest.mark.anyio
async def test_lying_content_length_smaller_than_actual_body_still_rejected():
    """A `Content-Length` that understates the real body must not bypass
    the size limit -- the stream counter is authoritative regardless."""
    data = b"\x00" * (MAX_CHART_IMAGE_BYTES + 1)
    request = _make_request(body=data, headers={"content-length": "10"})
    with pytest.raises(ImageTooLarge):
        await read_bounded_chart_image(request)


@pytest.mark.anyio
async def test_content_length_over_max_rejected_before_body_processing():
    calls = {"n": 0}

    async def receive():
        calls["n"] += 1
        raise AssertionError("body must not be read when Content-Length already exceeds max")

    scope = {
        "type": "http",
        "headers": [(b"content-length", str(MAX_CHART_IMAGE_BYTES + 1).encode())],
    }
    request = Request(scope, receive)
    with pytest.raises(ImageTooLarge):
        await read_bounded_chart_image(request)
    assert calls["n"] == 0


@pytest.mark.anyio
async def test_negative_content_length_rejected_400():
    request = _make_request(body=b"x", headers={"content-length": "-1"})
    with pytest.raises(InvalidContentLength):
        await read_bounded_chart_image(request)


@pytest.mark.anyio
async def test_malformed_content_length_rejected_400():
    request = _make_request(body=b"x", headers={"content-length": "not-a-number"})
    with pytest.raises(InvalidContentLength):
        await read_bounded_chart_image(request)


@pytest.mark.anyio
async def test_zero_content_length_rejected_as_empty_image():
    request = _make_request(body=b"", headers={"content-length": "0"})
    with pytest.raises(EmptyImage):
        await read_bounded_chart_image(request)


# --- signature ---------------------------------------------------------


def test_png_mime_with_png_bytes_accepted():
    validate_chart_image_signature("image/png", _PNG_SIGNATURE + b"rest")


def test_jpeg_mime_with_jpeg_bytes_accepted():
    validate_chart_image_signature("image/jpeg", _JPEG_SIGNATURE + b"rest")


def test_webp_mime_with_webp_bytes_accepted():
    validate_chart_image_signature("image/webp", _WEBP_HEADER)


def test_png_mime_with_jpeg_bytes_rejected():
    with pytest.raises(InvalidImageContent):
        validate_chart_image_signature("image/png", _JPEG_SIGNATURE + b"rest")


def test_jpeg_mime_with_png_bytes_rejected():
    with pytest.raises(InvalidImageContent):
        validate_chart_image_signature("image/jpeg", _PNG_SIGNATURE + b"rest")


def test_webp_mime_with_random_bytes_rejected():
    with pytest.raises(InvalidImageContent):
        validate_chart_image_signature("image/webp", b"not-a-real-webp-file")


def test_signature_mismatch_error_never_leaks_raw_bytes():
    marker = b"sk-secret-image-marker-999"
    with pytest.raises(InvalidImageContent) as excinfo:
        validate_chart_image_signature("image/png", marker)
    assert marker not in str(excinfo.value).encode()
