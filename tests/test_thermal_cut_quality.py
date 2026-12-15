import pytest
from pydantic import ValidationError

from werk24.models.thermal_cut_quality import (
    ThermalCutQuality,
    ThermalCutQualityDIN2310,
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
@pytest.mark.parametrize("name", ["thermal_cut_quality", "thermal_cut_quality_din_2310"])
def test_new_field_is_optional_for_existing_payloads(model, name):
    field = model.model_fields[name]
    assert not field.is_required()
    assert field.default is None
    assert model.model_json_schema()["properties"][name]["default"] is None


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

