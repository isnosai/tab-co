"""Round 7 tooling fixes (R7-V-03, -06 to -08, -10). Synthetic data only; a real bank name appears only
as a denylist input."""
from __future__ import annotations

import json

import pytest

from conftest import VAT_TASK, make_run, write_record
from tabco.pii import load_denylist, scan_text
from tabco.results import scan_results
from tabco.validate import RegistryError, load_registry

NBSP = chr(0xA0)


def _registry(tmp_path, **entry):
    f = tmp_path / "reviewers.json"
    f.write_text(json.dumps([{"handle": "x-y", "role": "accountant", "person_id": "p-3f9a2c71e4b0d596", **entry}]))
    return f


# ── R7-V-03, -10: a cédula after a comma, a short T.P. number ──────────────────────────────────
@pytest.mark.parametrize("note", ["Verificado por Pérez,79123456", "Pérez,79.123.456", "T.P. 98765",
                                  "tarjeta profesional No 98765", "T.P. 12.345"])
def test_more_identifier_numbers_in_a_note_are_refused(tmp_path, note):
    with pytest.raises(RegistryError, match="identifier_number"):
        load_registry(_registry(tmp_path, note=note))


@pytest.mark.parametrize("note", [f"revisó un ajuste de COP{NBSP}1.500.000", "una diferencia de 1,234567 %",
                                  "una diferencia de 450.000 pesos", "USD 1.500.000",
                                  "T.P. verificada en la JCC el 14.12.2026", "T.P. vigente desde 2019"])
def test_amounts_decimals_and_dates_in_a_note_still_load(tmp_path, note):  # R7-V-06
    assert load_registry(_registry(tmp_path, note=note))[0]["note"] == note


# ── R7-V-07 (c): one finding per position ──────────────────────────────────────────────────────
def test_a_bank_name_in_capitals_is_reported_once():
    found = [f for f in scan_text("Pago con AV. VILLAS hoy", load_denylist()) if f.kind == "denylisted_organization"]
    assert len(found) == 1, found


# ── R7-V-08: a task.json of another shape does not crash the expert-sheet check ─────────────────
@pytest.mark.parametrize("content", ["[]", "null", '{"criteria": 5}', "not json"])
def test_require_current_criteria_survives_a_malformed_task_json(tmp_path, content):
    from tabco import agreement
    res, tasks = tmp_path / "results", tmp_path / "tasks"
    (tasks / VAT_TASK).mkdir(parents=True)
    (tasks / VAT_TASK / "task.json").write_text(content, encoding="utf-8")
    write_record(make_run(res, VAT_TASK, "cfg", "r1", {"j1": {"C-001": "pass"}}), criteria_sha256="e" * 64)
    runs, _ = scan_results(res)
    assert "cannot check" in agreement.require_current_criteria(runs, tasks)


def test_allow_mixed_help_names_the_current_criteria_check():
    from tabco import agreement
    assert "current task.json" in agreement._ALLOW_MIXED_HELP
