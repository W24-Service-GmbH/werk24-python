import pytest
from pydantic import TypeAdapter, ValidationError

from werk24.models.thermal_cut_quality import (
    ThermalCutQuality,
    ThermalCutQualityDIN2310,
    ThermalCutQualityType,
)
from werk24.models.v1.roughness import W24RoughnessLabel
from werk24.models.v2.models import Roughness


def test_designation_round_trips_without_conflating_ranges_and_units():
    value = ThermalCutQuality(perpendicularity_range=2, rz5_range=3, tolerance_class=1)
    assert ThermalCutQuality.model_validate_json(value.model_dump_json()) == value
    assert value.model_dump() == {
        "standard": "ISO 9013", "perpendicularity_range": 2,
        "rz5_range": 3, "tolerance_class": 1,
    }


def test_standard_alone_does_not_infer_quality():
    assert ThermalCutQuality().model_dump() == {
        "standard": "ISO 9013", "perpendicularity_range": None,
        "rz5_range": None, "tolerance_class": None,
    }


@pytest.mark.parametrize("model", [W24RoughnessLabel, Roughness])
def test_field_is_optional_for_existing_payloads(model):
    field = model.model_fields["thermal_cut_quality"]
    assert not field.is_required()
    assert field.default is None
    assert model.model_json_schema()["properties"]["thermal_cut_quality"]["default"] is None


@pytest.mark.parametrize("model", [W24RoughnessLabel, Roughness])
def test_one_field_carries_every_standard(model):
    assert not any(
        name.startswith("thermal_cut_quality_") for name in model.model_fields
    )


@pytest.mark.parametrize(
    "payload, expected",
    [
        (
            {"standard": "ISO 9013", "perpendicularity_range": 2, "rz5_range": 3},
            ThermalCutQuality(perpendicularity_range=2, rz5_range=3),
        ),
        (
            {"standard": "DIN 2310", "cut_surface_quality": "II", "dimensional_tolerance_class": "B"},
            ThermalCutQualityDIN2310(cut_surface_quality="II", dimensional_tolerance_class="B"),
        ),
        # Sent before DIN 2310 existed: no standard named, read as ISO 9013.
        ({"perpendicularity_range": 1}, ThermalCutQuality(perpendicularity_range=1)),
    ],
)
def test_the_standard_picks_the_model(payload, expected):
    adapter = TypeAdapter(ThermalCutQualityType)
    value = adapter.validate_python(payload)
    assert type(value) is type(expected)
    assert value == expected
    assert adapter.validate_json(adapter.dump_json(value)) == value


def test_an_unknown_standard_is_refused():
    with pytest.raises(ValidationError):
        TypeAdapter(ThermalCutQualityType).validate_python({"standard": "ISO 1234"})


def test_roughness_round_trips_a_din_2310_designation():
    field = W24RoughnessLabel.model_fields["thermal_cut_quality"]
    adapter = TypeAdapter(field.annotation)
    value = ThermalCutQualityDIN2310(cut_surface_quality="I", dimensional_tolerance_class="A")
    assert adapter.validate_json(adapter.dump_json(value)) == value


@pytest.mark.parametrize("field", ["perpendicularity_range", "rz5_range", "tolerance_class"])
@pytest.mark.parametrize("value", [-1, 10])
def test_designation_components_are_single_digits(field, value):
    with pytest.raises(ValidationError):
        ThermalCutQuality(**{field: value})


def test_din_2310_designation_round_trips():
    value = ThermalCutQualityDIN2310(
        cut_surface_quality="II", dimensional_tolerance_class="B"
    )
    assert ThermalCutQualityDIN2310.model_validate_json(value.model_dump_json()) == value
    assert value.model_dump() == {
        "standard": "DIN 2310",
        "cut_surface_quality": "II",
        "dimensional_tolerance_class": "B",
    }


def test_din_2310_standard_alone_does_not_infer_quality():
    assert ThermalCutQualityDIN2310().model_dump() == {
        "standard": "DIN 2310",
        "cut_surface_quality": None,
        "dimensional_tolerance_class": None,
    }


@pytest.mark.parametrize(
    "kwargs",
    [
        {"cut_surface_quality": "IV"},
        {"cut_surface_quality": "2"},
        {"dimensional_tolerance_class": "C"},
        {"standard": "ISO 9013"},
    ],
)
def test_din_2310_rejects_what_the_standard_does_not_define(kwargs):
    with pytest.raises(ValidationError):
        ThermalCutQualityDIN2310(**kwargs)

