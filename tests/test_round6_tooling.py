"""Round 6 tooling fixes (R6-V-07 to -10). Synthetic data only: the 0000 block, .example domains; a
real bank name appears only as a denylist input."""
from __future__ import annotations

import json

import pytest

from conftest import TASKS, VAT_TASK, make_run, write_record
from tabco.grade import criteria_sha256
from tabco.pii import load_denylist, scan_text
from tabco.results import MixedGradingError, scan_results
from tabco.validate import RegistryError, load_registry


def _denied(text):
    return {f.value for f in scan_text(text, load_denylist()) if f.kind == "denylisted_organization"}


# ── R6-V-07: "N.I.T.830123456-4", the number right after the final dot ───────────────────────
@pytest.mark.parametrize("text", ["Proveedor N.I.T.830123456-4", "Cliente R.U.T.830123456-4", "N.I.T.830.123.456-4"])
def test_a_nit_right_after_the_final_dot_needs_the_0000_block(text):
    assert "identifier_not_fictitious" in {f.kind for f in scan_text(text, [])}, text


def test_a_dot_starting_another_abbreviation_is_still_no_nit_keyword():
    assert "identifier_not_fictitious" not in {f.kind for f in scan_text("la n.i.t.a. 830123456", [])}


# ── R6-V-08: the AV. address exemption needs a street number; the comma rule only before legal forms ──
@pytest.mark.parametrize("text", [
    "Consignación en AV. Villas de Chapinero por COP 3.480.000",
    "ABONO ACH AV. VILLAS DE PANIFICADORA DUITAMA",
    "un crédito con AV. Villas De Vivienda",
    "AV. VILLAS DE CHAPINERO 2026-11-03",
])
def test_av_villas_followed_by_de_without_a_street_number_is_the_bank(text):
    assert _denied(text), text


@pytest.mark.parametrize("text", [
    "AV. VILLAS DE GRANADA 10-20", "Av. Villas de Granada # 10-20", "AV. Villas de Granada No. 12",
    "Diríjase al banco, Av. Villas de Granada 10-20",
])
def test_an_address_on_av_villas_de_with_a_street_number_stays_clean(text):
    assert not _denied(text), (text, _denied(text))


@pytest.mark.parametrize("text", ["Protección, S.A.", "Banco AV. Villas", "Banco AV Villas"])
def test_legal_forms_and_the_bank_name_are_still_caught(text):
    assert _denied(text), text


# ── R6-V-09: the reviewer-note scan reads cédula shapes, not dates or article numbers ──────────
def _registry(tmp_path, **entry):
    f = tmp_path / "reviewers.json"
    f.write_text(json.dumps([{"handle": "x-y", "role": "accountant", "person_id": "p-3f9a2c71e4b0d596", **entry}]))
    return f


@pytest.mark.parametrize("note", [
    "T.P. verificada en la JCC el 14.12.2026", "consultado el 2026.12.14", "conoce el art. 1.2.1.27.4 del DUR",
    "revisó el DUR 1.6.1.13.2.30", "revisó un ajuste de COP 1.500.000", "revisó un ajuste de $ 1.500.000",
])
def test_dates_articles_and_amounts_in_a_note_load(tmp_path, note):
    assert load_registry(_registry(tmp_path, note=note))[0]["note"] == note


@pytest.mark.parametrize("note", ["verificada con 79.123.456", "registro 79123456 consultado",
                                  "cédula 123.456 verificada", "número 123456-T"])
def test_cedula_shaped_numbers_in_a_note_are_still_refused(tmp_path, note):
    with pytest.raises(RegistryError, match="identifier_number"):
        load_registry(_registry(tmp_path, note=note))


# ── R6-V-10: the expert sheet and judges-to-csv compare each run with the current task.json ────
def _vat_verdicts():
    return {c["id"]: "pass" for c in json.loads((TASKS / VAT_TASK / "task.json").read_text(encoding="utf-8"))["criteria"]}


def _current_hash():
    return criteria_sha256(json.loads((TASKS / VAT_TASK / "task.json").read_text(encoding="utf-8")))


def test_export_sheet_refuses_runs_graded_against_an_older_rubric(tmp_path, capsys):
    from tabco import agreement
    res = tmp_path / "results"
    for ts in ("r1", "r2"):
        write_record(make_run(res, VAT_TASK, "cfg", ts, {"j1": _vat_verdicts()}), criteria_sha256="c" * 64)
    out = tmp_path / "compartir" / "hoja.csv"
    assert agreement.main(["export-sheet", str(res), str(out), "--per-task", "2"]) == 2
    assert "differ from the current task.json" in capsys.readouterr().err and not out.exists()


def test_require_current_criteria_passes_current_runs_and_warns_on_unknown(tmp_path):
    from tabco import agreement
    res = tmp_path / "results"
    write_record(make_run(res, VAT_TASK, "cfg", "r1", {"j1": _vat_verdicts()}), criteria_sha256=_current_hash())
    make_run(res, VAT_TASK, "cfg", "r2", {"j1": _vat_verdicts()}, grading=False)
    runs, _ = scan_results(res)
    current = [r for r in runs if r.timestamp == "r1"]
    assert agreement.require_current_criteria(current, TASKS) == ""
    assert "cannot check" in agreement.require_current_criteria(runs, TASKS)


def test_require_current_criteria_refuses_stale_runs_unless_allow_mixed(tmp_path):
    from tabco import agreement
    res = tmp_path / "results"
    write_record(make_run(res, VAT_TASK, "cfg", "r1", {"j1": _vat_verdicts()}), criteria_sha256="d" * 64)
    runs, _ = scan_results(res)
    with pytest.raises(MixedGradingError, match="differ from the current task.json"):
        agreement.require_current_criteria(runs, TASKS)
    assert "WARNING: --allow-mixed" in agreement.require_current_criteria(runs, TASKS, allow_mixed=True)


@pytest.mark.parametrize("text,hit", [
    ("Pago PSE a Av. Villas", True), ("Av. Villas de Chapinero por COP 3.480.000", True),
    ("Av. Villas de Granada # 10-20", False), ("la av. Boyacá 12-30", False),
])
def test_mixed_case_av_villas_with_a_dot(text, hit):  # R6-V-08
    assert bool(_denied(text)) is hit, (text, _denied(text))
