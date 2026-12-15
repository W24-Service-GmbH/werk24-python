"""Tests for the depth of a radius.

A radius milled into a face is dimensioned with its depth after the depth
symbol (``6x R3 ↧1.2``). ``Radius.depth`` carries it, in the same ``Depth``
model a bore or a thread uses.

The field defaults to ``None`` so that a response from a server that predates
it still parses, and a client that predates it ignores it.
"""

from decimal import Decimal

from werk24 import (
    Confidence,
    Depth,
    DepthType,
    Radius,
    ResponseFeaturesComponentDrawing,
    Size,
    SizeType,
)


def _mm(value: str) -> Size:
    return Size(
        size_type=SizeType.LINEAR,
        value=Decimal(value),
        tolerance=None,
        unit="millimeter",
    )


def _milled() -> Radius:
    return Radius(
        reference_id=1,
        label="6x R3 ↧1.2",
        confidence=Confidence(score=Decimal("0.97")),
        quantity=6,
        size=_mm("3"),
        depth=Depth(depth_type=DepthType.SIZE, size=_mm("1.2")),
    )


def test_a_radius_carries_its_depth():
    radius = _milled()
    assert radius.depth.depth_type == DepthType.SIZE
    assert radius.depth.size.value == Decimal("1.2")
    assert radius.depth.size.unit == "millimeter"


def test_a_radius_without_a_depth_has_none():
    radius = Radius(
        reference_id=2,
        label="R5",
        confidence=None,
        quantity=1,
        size=_mm("5"),
    )
    assert radius.depth is None


def test_the_depth_round_trips_through_json():
    radius = _milled()
    assert Radius.model_validate_json(radius.model_dump_json()) == radius


def test_a_payload_without_the_field_still_parses():
    payload = _milled().model_dump(mode="json")
    del payload["depth"]
    assert Radius.model_validate(payload).depth is None


def test_a_response_carries_the_depth_of_its_radii():
    response = ResponseFeaturesComponentDrawing(radii=[_milled()])
    parsed = ResponseFeaturesComponentDrawing.model_validate_json(
        response.model_dump_json()
    )
    assert parsed.radii[0].depth.size.value == Decimal("1.2")
