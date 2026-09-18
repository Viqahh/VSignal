"""Chart-image validation: MIME allowlist, size limit, digest, and raw-byte
absence from the resulting envelope."""

from __future__ import annotations

import hashlib

import pytest

from app.chart_review.image import (
    ALLOWED_CHART_IMAGE_MIME_TYPES,
    MAX_CHART_IMAGE_BYTES,
    ChartImageInput,
    ChartImagePayload,
    ChartImageValidationError,
    build_chart_image_input,
    build_chart_image_payload,
)


def test_png_accepted():
    data = b"\x89PNG" + b"x" * 100
    result = build_chart_image_input(data, mime_type="image/png")
    assert result.mime_type == "image/png"
    assert result.byte_length == len(data)
    assert result.content_digest == hashlib.sha256(data).hexdigest()


def test_jpeg_accepted():
    result = build_chart_image_input(b"jpeg-bytes", mime_type="image/jpeg")
    assert result.mime_type == "image/jpeg"


def test_webp_accepted():
    result = build_chart_image_input(b"webp-bytes", mime_type="image/webp")
    assert result.mime_type == "image/webp"


def test_unsupported_mime_rejected():
    with pytest.raises(ChartImageValidationError, match="unsupported"):
        build_chart_image_input(b"data", mime_type="image/gif")


def test_empty_input_rejected():
    with pytest.raises(ChartImageValidationError, match="empty"):
        build_chart_image_input(b"", mime_type="image/png")


def test_exactly_max_bytes_accepted():
    data = b"x" * MAX_CHART_IMAGE_BYTES
    result = build_chart_image_input(data, mime_type="image/png")
    assert result.byte_length == MAX_CHART_IMAGE_BYTES


def test_over_max_bytes_rejected():
    data = b"x" * (MAX_CHART_IMAGE_BYTES + 1)
    with pytest.raises(ChartImageValidationError, match="exceeds"):
        build_chart_image_input(data, mime_type="image/png")


def test_allowlist_is_exactly_three_mime_types():
    assert ALLOWED_CHART_IMAGE_MIME_TYPES == frozenset(
        {"image/png", "image/jpeg", "image/webp"}
    )


def test_digest_is_deterministic():
    data = b"same bytes twice"
    first = build_chart_image_input(data, mime_type="image/png")
    second = build_chart_image_input(data, mime_type="image/png")
    assert first.content_digest == second.content_digest


def test_digest_changes_with_content():
    a = build_chart_image_input(b"aaa", mime_type="image/png")
    b = build_chart_image_input(b"bbb", mime_type="image/png")
    assert a.content_digest != b.content_digest


def test_raw_bytes_never_appear_in_result_repr():
    secret_marker = "MARKER_" + "z" * 40
    data = secret_marker.encode()
    result = build_chart_image_input(data, mime_type="image/png")
    assert secret_marker not in repr(result)
    assert secret_marker not in str(result)


def test_raw_bytes_never_appear_in_error_text():
    secret_marker = "MARKER_" + "y" * 40
    data = (secret_marker + "!").encode()  # not a valid mime -> triggers an error
    try:
        build_chart_image_input(data, mime_type="application/pdf")
    except ChartImageValidationError as exc:
        assert secret_marker not in str(exc)
    else:
        raise AssertionError("expected ChartImageValidationError")


# --- Finding 1: ChartImagePayload — ephemeral bytes are accessible to a
# provider but mechanically hidden from repr()/str(). ----------------------


def test_chart_image_payload_data_is_accessible():
    marker = b"MARKER_ACCESSIBLE_BYTES_1234567890"
    payload = build_chart_image_payload(marker, mime_type="image/png")
    assert payload.data == marker
    assert payload.envelope.byte_length == len(marker)


def test_chart_image_payload_bytes_never_in_repr_or_str():
    secret_marker = "MARKER_" + "p" * 40
    data = secret_marker.encode()
    payload = build_chart_image_payload(data, mime_type="image/png")
    assert secret_marker not in repr(payload)
    assert secret_marker not in str(payload)
    # the safe envelope's own digest/metadata is still visible
    assert payload.envelope.content_digest in repr(payload)


def test_chart_image_payload_envelope_matches_build_chart_image_input():
    data = b"identical bytes for envelope comparison"
    payload = build_chart_image_payload(data, mime_type="image/jpeg")
    envelope = build_chart_image_input(data, mime_type="image/jpeg")
    assert payload.envelope == envelope


# --- Finding 1 (second-round hardening): direct ChartImagePayload
# construction cannot bypass validation -- envelope is derived, not
# caller-supplied. -----------------------------------------------------


def test_direct_construction_still_rejects_empty_bytes():
    with pytest.raises(ChartImageValidationError, match="empty"):
        ChartImagePayload(mime_type="image/png", data=b"")


def test_direct_construction_still_rejects_over_max_bytes():
    data = b"x" * (MAX_CHART_IMAGE_BYTES + 1)
    with pytest.raises(ChartImageValidationError, match="exceeds"):
        ChartImagePayload(mime_type="image/png", data=data)


def test_direct_construction_still_rejects_unsupported_mime():
    with pytest.raises(ChartImageValidationError, match="unsupported"):
        ChartImagePayload(mime_type="image/gif", data=b"some bytes")


def test_envelope_is_not_a_constructor_parameter():
    """`envelope` cannot be supplied by a caller at all -- it is
    `field(init=False)`, so a metadata/data mismatch is impossible by
    construction, not merely discouraged."""
    with pytest.raises(TypeError):
        ChartImagePayload(  # type: ignore[call-arg]
            mime_type="image/png",
            data=b"real bytes",
            envelope=ChartImageInput(
                mime_type="image/png", byte_length=999, content_digest="f" * 64
            ),
        )


def test_direct_construction_envelope_always_derived_from_actual_bytes():
    data = b"the real bytes that must be digested"
    payload = ChartImagePayload(mime_type="image/png", data=data)
    assert payload.envelope.content_digest == hashlib.sha256(data).hexdigest()
    assert payload.envelope.byte_length == len(data)


def test_no_caller_supplied_digest_can_become_authoritative_for_different_bytes():
    """There is no code path -- builder or direct construction -- through
    which a caller-chosen digest/length can end up describing bytes other
    than the ones actually carried by the payload."""
    real_bytes = b"AAAA-real-chart-bytes-AAAA"
    payload = build_chart_image_payload(real_bytes, mime_type="image/png")
    forged_digest = "0" * 64
    assert payload.envelope.content_digest != forged_digest
    assert payload.envelope.content_digest == hashlib.sha256(real_bytes).hexdigest()
