"""Tests for the text columns of a bill of material row.

A parts list often carries more columns than position, part number,
designation, material, quantity and weight: the cut length of a profile, the
dimensions of the part, its surface finish, the raw part it is made from and
that raw part's size, the sheet of the drawing set that shows it, and a
free-text description of the part beside its name. ``BillOfMaterialRow``
carries each as the text the drawing wrote.

All seven default to None so that a response from a server that predates them
still parses, and a client that predates them ignores them.
"""

import pytest

from werk24 import BillOfMaterial, BillOfMaterialRow

COLUMNS = {
    "length": "1250",
    "dimensions": "40x40x3",
    "surface": "galvanized",
    "raw_part": "Round bar 30",
    "raw_dimensions": "Ø30x125",
    "sheet_number": "2",
    "description": "Welded frame, deburred and primed",
}


def test_a_row_without_the_columns_still_parses():
    """A server that predates the fields sends rows without them."""
    row = BillOfMaterialRow.model_validate(
        {"position": "1", "designation": "Housing", "material_options": []}
    )

    for name in COLUMNS:
        assert getattr(row, name) is None


@pytest.mark.parametrize("name", list(COLUMNS))
def test_each_column_is_an_optional_string(name: str):
    field = BillOfMaterialRow.model_fields[name]

    assert field.default is None
    assert not field.is_required()
    assert field.description


@pytest.mark.parametrize("name, text", list(COLUMNS.items()))
def test_each_column_survives_a_round_trip(name: str, text: str):
    row = BillOfMaterialRow(position="1", **{name: text})
    payload = row.model_dump(mode="json")

    assert payload[name] == text
    assert getattr(BillOfMaterialRow.model_validate(payload), name) == text


def test_a_table_keeps_the_columns_of_every_row():
    table = BillOfMaterial(
        reference_id=1,
        rows=[
            BillOfMaterialRow(position="1", designation="Frame tube", **COLUMNS),
            BillOfMaterialRow(position="2", designation="Cover"),
        ],
    )
    parsed = BillOfMaterial.model_validate_json(table.model_dump_json())

    assert parsed.rows[0].model_dump(include=set(COLUMNS)) == COLUMNS
    assert parsed.rows[1].length is None
    assert parsed == table


def test_a_column_is_text_not_a_number():
    """The cell goes out as written; a number is not a valid value."""
    with pytest.raises(ValueError):
        BillOfMaterialRow(position="1", length=1250)


def test_the_description_is_kept_apart_from_the_designation():
    """A parts list with a name column and a description column keeps both."""
    row = BillOfMaterialRow.model_validate(
        {
            "position": "3",
            "designation": "Frame",
            "description": "Welded frame, deburred and primed",
        }
    )

    assert row.designation == "Frame"
    assert row.description == "Welded frame, deburred and primed"
