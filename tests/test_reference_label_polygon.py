"""Tests for the label polygon of a reference position.

``ReferencePosition.polygon`` is where a feature sits on the drawing: for a
dimension, the two ends of its dimension line. ``label_polygon`` adds the
area of the feature's text, the value a person reads, as the four corners of
the rectangle around it, turned with the text. A client highlights or
balloons the text from it without computing a rotation.

It defaults to None, so a response from a server that predates it still
parses, and a reference without text of its own looks as before.
"""

from werk24 import ResponseReferencePositions
from werk24.models.v2.enums import CoordinateSpace
from werk24.models.v2.models import Polygon, ReferencePosition


def _line() -> Polygon:
    return Polygon(
        coordinate_space=CoordinateSpace.PIXEL_SPACE,
        coordinates=[(100, 200), (300, 200)],
    )


def test_without_a_label_it_is_none():
    assert ReferencePosition(reference_id=7, polygon=_line()).label_polygon is None


def test_a_rotated_label_keeps_its_four_corners_in_order():
    # A label written upwards: read from bottom to top, so its top-left as
    # read is the bottom-left corner on the page.
    corners = [(410, 380), (410, 300), (430, 300), (430, 380)]
    position = ReferencePosition(
        reference_id=7,
        polygon=_line(),
        label_polygon=Polygon(
            coordinate_space=CoordinateSpace.PIXEL_SPACE, coordinates=corners
        ),
    )
    assert position.label_polygon.coordinates == corners


def test_a_response_without_the_field_still_parses():
    payload = {
        "ask_type": "REFERENCE_POSITIONS",
        "reference_positions": [
            {
                "reference_id": 7,
                "polygon": {
                    "coordinate_space": "PIXEL_SPACE",
                    "coordinates": [[100, 200], [300, 200]],
                },
            }
        ],
    }
    response = ResponseReferencePositions.model_validate(payload)
    assert response.reference_positions[0].label_polygon is None


def test_a_response_with_the_field_round_trips():
    payload = {
        "ask_type": "REFERENCE_POSITIONS",
        "reference_positions": [
            {
                "reference_id": 7,
                "polygon": {
                    "coordinate_space": "PIXEL_SPACE",
                    "coordinates": [[100, 200], [300, 200]],
                },
                "label_polygon": {
                    "coordinate_space": "PIXEL_SPACE",
                    "coordinates": [[180, 170], [220, 170], [220, 190], [180, 190]],
                },
            }
        ],
    }
    response = ResponseReferencePositions.model_validate(payload)
    again = ResponseReferencePositions.model_validate_json(response.model_dump_json())
    assert again.reference_positions[0].label_polygon.coordinates == [
        (180, 170),
        (220, 170),
        (220, 190),
        (180, 190),
    ]
