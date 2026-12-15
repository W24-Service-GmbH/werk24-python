"""Structured quality designations for thermally cut edges."""

from typing import Annotated, Any, Literal, Optional, Union

from pydantic import BaseModel, Discriminator, Field, Tag


class ThermalCutQuality(BaseModel):
    """ISO 9013 designation as written on the drawing.

    The three digits describe the perpendicularity/angularity tolerance range,
    the mean profile height Rz5 range, and the tolerance class, respectively.
    Missing digits remain null; no quality value is inferred from the standard
    alone. These are designation numbers, not dimensional tolerances.
    """

    standard: Literal["ISO 9013"] = "ISO 9013"
    perpendicularity_range: Optional[int] = Field(
        None, ge=0, le=9,
        description="First designation digit: perpendicularity/angularity tolerance range.",
    )
    rz5_range: Optional[int] = Field(
        None, ge=0, le=9,
        description="Second designation digit: mean profile height Rz5 range.",
    )
    tolerance_class: Optional[int] = Field(
        None, ge=0, le=9,
        description="Third designation digit: tolerance class.",
    )


class ThermalCutQualityDIN2310(BaseModel):
    """DIN 2310 designation of a thermally cut edge, as written on the drawing.

    The older German designation that ISO 9013 replaced, still found on
    drawings: ``DIN 2310-IIB`` is quality II of the cut surface and class B
    of the dimensional tolerances. A part the drawing left off remains null;
    nothing is converted to an ISO 9013 designation, because the classes do
    not map one to one.
    """

    standard: Literal["DIN 2310"] = "DIN 2310"
    cut_surface_quality: Optional[Literal["I", "II"]] = Field(
        None,
        description="Quality of the cut surface, as the Roman numeral the drawing wrote.",
    )
    dimensional_tolerance_class: Optional[Literal["A", "B"]] = Field(
        None,
        description="Class of the dimensional tolerances of the cut part (A or B).",
    )


def _standard(value: Any) -> str:
    """The standard a designation names; ISO 9013 when it names none.

    Designations sent before DIN 2310 was added carry no other standard, so
    one without the key is read as ISO 9013, as it always was.
    """
    if isinstance(value, BaseModel):
        return getattr(value, "standard", "ISO 9013")
    if isinstance(value, dict):
        return value.get("standard") or "ISO 9013"
    return "ISO 9013"


ThermalCutQualityType = Annotated[
    Union[
        Annotated[ThermalCutQuality, Tag("ISO 9013")],
        Annotated[ThermalCutQualityDIN2310, Tag("DIN 2310")],
    ],
    Discriminator(_standard),
]
"""A cut-quality designation of a thermally cut edge, by the standard it follows.

``standard`` says which model it is: ``ISO 9013`` (``ThermalCutQuality``) or
``DIN 2310`` (``ThermalCutQualityDIN2310``).
"""
