"""Spreadsheet sources: schema, whitelisted number formats, and what the format applies to."""

import json

import openpyxl
import pytest

from tabco import AUTHORING_DIR
from tabco.build_documents import SpecError, build_xlsx, check_xlsx_spec


def _build(tmp_path, sheet):
    src = tmp_path / "hoja.xlsx.json"
    src.write_text(json.dumps({"sheets": [sheet]}), encoding="utf-8")
    dst = tmp_path / "hoja.xlsx"
    build_xlsx(src, dst)
    return openpyxl.load_workbook(dst)["Datos"]


def test_number_format_applies_to_numbers_only(tmp_path):
    ws = _build(tmp_path, {"name": "Datos", "number_format": "#,##0",
                           "rows": [["Concepto", "Valor", "Marca"], ["Saldo", 179107351, True], ["Cheque", "1176", 2.5]]})
    assert ws["B2"].value == 179107351 and ws["B2"].data_type == "n" and ws["B2"].number_format == "#,##0"
    assert ws["C3"].number_format == "#,##0"
    assert ws["C2"].value is True and ws["C2"].number_format == "General"     # bools are not amounts
    assert ws["B3"].value == "1176" and ws["B3"].number_format == "General"   # identifiers stored as text


def test_sheet_without_number_format_is_unchanged(tmp_path):
    ws = _build(tmp_path, {"name": "Datos", "rows": [["a", "b"], [1, 2]]})
    assert ws["A2"].number_format == "General" and ws["A2"].value == 1


@pytest.mark.parametrize("fmt", ['"Bancolombia NIT 890.903.938-8 " #,##0', "#,##0;[Red]-#,##0", "0.000%"])
def test_free_number_formats_are_refused(tmp_path, fmt):
    with pytest.raises(SpecError, match="number_format"):
        _build(tmp_path, {"name": "Datos", "number_format": fmt, "rows": [["a"], [1]]})


@pytest.mark.parametrize("spec", [
    {"sheets": [{"name": "Datos", "rows": [], "numberformat": "#,##0"}]},   # misspelled key
    {"sheets": [{"name": "Datos", "rows": []}], "author": "x"},            # unknown top-level key
    {"sheets": [{"rows": []}]},                                            # no name
])
def test_unknown_or_missing_keys_are_refused(spec):
    with pytest.raises(SpecError):
        check_xlsx_spec(spec)


def test_every_authoring_spreadsheet_matches_the_schema():
    specs = sorted(AUTHORING_DIR.rglob("*.xlsx.json"))
    assert specs
    for p in specs:
        check_xlsx_spec(json.loads(p.read_text(encoding="utf-8")), str(p.relative_to(AUTHORING_DIR)))


def test_formula_strings_are_refused(tmp_path):
    # R2-CD-20: "=B2+B3" would be written as a formula without a cached value (read as NaN)
    with pytest.raises(SpecError):
        _build(tmp_path, {"name": "Datos", "rows": [["Concepto", "Valor"], ["a", 1], ["Total", "=B2+B3"]]})
    ws = _build(tmp_path, {"name": "Datos", "rows": [["Concepto", "Nota"], ["a", "igual a B2 (= saldo)"]]})
    assert ws["B2"].value == "igual a B2 (= saldo)"
