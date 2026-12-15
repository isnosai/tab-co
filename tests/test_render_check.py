"""tabco-render-check shows the judge's (patched) view and flags what can still hide figures."""

import datetime

import openpyxl
import pytest

from tabco import render_check


def _wb(path, rows, title="Hoja"):
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = title
    for r in rows:
        ws.append(r)
    wb.save(path)
    return path


CASES = {
    "mixed": [["Concepto", "Valor"], ["Saldo", 199540800.0], ["Tarifa GMF", 0.004]],
    "blank": [["C", "V"], ["a", 12345678901], ["b", None]],
    "object": [["C", "V"], ["a", 199540800.5], ["b", "N/A"], ["c", 0.004]],
    "fractions": [["C", "V", "W"], ["a", 5172558, 0.7701], ["b", 0.7701, None]],
    "dupes": [["Débito", "Débito", None], ["x", 1, 2], [None, None, None], ["y", 3, 4]],
    "dates": [["F", "V"], [datetime.datetime(2026, 11, 30), 1], [datetime.datetime(2026, 12, 1), 2]],
    "wide": [[f"c{i}" for i in range(22)], [i + 0.123456 for i in range(22)]],
}


def test_formula_without_cached_value_is_flagged(tmp_path):
    f = _wb(tmp_path / "f.xlsx", [["Concepto", "Valor"], ["a", 10], ["b", 20], ["Total", "=B2+B3"]])
    findings, _, _ = render_check.check(f)
    assert any("without a cached value" in x and "Hoja!B4" in x for x in findings)


def test_mixed_magnitudes_are_not_flagged_in_the_judges_view(tmp_path):
    # R2-CD-01: the grader prints 199540800 and 0.004; render-check must not raise a false alarm.
    f = _wb(tmp_path / "s.xlsx", CASES["mixed"])
    findings, text, _ = render_check.check(f)
    assert "199540800" in text and "0.004" in text and "e+08" not in text
    assert findings == []


def test_unpatched_mode_shows_plain_lab_core(tmp_path):
    pytest.importorskip("pandas")
    f = _wb(tmp_path / "s.xlsx", CASES["mixed"])
    _, text, renderer = render_check.check(f, unpatched=True)
    assert "1.995408e+08" in text and "plain lab-core" in renderer


def test_wide_lines_are_flagged(tmp_path):
    f = _wb(tmp_path / "w.xlsx", [["Detalle"], ["x" * 400]])
    findings, _, _ = render_check.check(f)
    assert any("longer than 300" in x for x in findings)


def test_wide_fraction_sheet_is_measured_on_the_patched_text(tmp_path):
    # 22 fraction columns: the judge's line is longer than plain lab-core's.
    f = _wb(tmp_path / "w22.xlsx", CASES["wide"])
    _, text, _ = render_check.check(f)
    assert "0.123456" in text and "21.123456" in text


def test_block_layout_notes_are_flagged(tmp_path):
    rows = [["Nota 1. GMF", None, None, None], ["Cuenta", "Tercero", "Débito", "Crédito"],
            ["53059501", "Banco", 676022, None], ["11100501", "Banco", None, 676022], [None] * 4,
            ["Nota 2. Comisiones", None, None, None], ["Cuenta", "Tercero", "Débito", "Crédito"]]
    findings, text, _ = render_check.check(_wb(tmp_path / "b.xlsx", rows))
    assert "Unnamed: 2" in text
    assert any("appear only as data rows" in x and "Hoja (rows 2, 7)" in x for x in findings)


def test_nature_column_with_debit_or_credit_values_is_not_flagged(tmp_path):
    rows = [["Código", "Nombre", "Naturaleza"], ["11100501", "Bancos", "Débito"], ["22050501", "Proveedores", "Crédito"]]
    assert render_check.check(_wb(tmp_path / "plan.xlsx", rows))[0] == []


def test_header_with_debit_credit_is_not_flagged(tmp_path):
    rows = [["Nota", "Cuenta", "Débito", "Crédito"], ["1", "53059501", 676022, None], ["1", "11100501", None, 676022]]
    assert render_check.check(_wb(tmp_path / "h.xlsx", rows))[0] == []


def test_clean_workbook_passes(tmp_path):
    f = _wb(tmp_path / "ok.xlsx", [["Concepto", "Valor"], ["Saldo", 199540800], ["Ajustado", 206122560]])
    findings, text, _ = render_check.check(f)
    assert findings == [] and "199540800" in text
    assert render_check.main([str(tmp_path / "ok.xlsx")]) == 0


def _patch_lab_core_for_this_test(monkeypatch):
    """apply_patch() rebinds three lab-core attributes; register all three with monkeypatch so
    that they are restored after the test (R3-CD-13: restoring only _extract_text leaked the
    two temperature patches into every later test). Same approach as tests/test_grade_patch.py."""
    from lab_core.evaluation import judge, scoring
    from tabco import grade
    monkeypatch.setattr(judge, "anthropic_temperature_body", judge.anthropic_temperature_body)
    monkeypatch.setattr(scoring, "_extract_text", scoring._extract_text)
    monkeypatch.setattr(scoring, "temperature_body", scoring.temperature_body)
    grade.apply_patch()
    return scoring


@pytest.mark.parametrize("name", sorted(CASES))
def test_render_check_text_is_exactly_the_patched_graders_text(tmp_path, name, monkeypatch):
    # R2-CD-01: what the maintainer reads must be what the judge reads.
    pytest.importorskip("lab_core.evaluation.judge")
    f = _wb(tmp_path / f"{name}.xlsx", CASES[name])
    scoring = _patch_lab_core_for_this_test(monkeypatch)
    judge_text = scoring.read_deliverable_as_text(f)
    assert render_check.check(f)[1] == judge_text


def test_parity_test_leaves_lab_core_unpatched(tmp_path, monkeypatch):
    # R3-CD-13: after the parity test's teardown, lab-core is exactly as imported.
    pytest.importorskip("lab_core.evaluation.judge")
    from lab_core.evaluation import judge, scoring
    before = (judge.anthropic_temperature_body, scoring._extract_text, scoring.temperature_body)
    with monkeypatch.context() as m:
        _patch_lab_core_for_this_test(m)
        assert judge.anthropic_temperature_body("claude-sonnet-4-6", 0.0) == {}
    assert (judge.anthropic_temperature_body, scoring._extract_text, scoring.temperature_body) == before
    assert judge.anthropic_temperature_body("claude-sonnet-4-6", 0.0) == {"temperature": 0.0}


@pytest.mark.parametrize("name", sorted(CASES))
def test_approximation_has_the_same_tokens_as_the_patched_view(tmp_path, name):
    pytest.importorskip("pandas")
    f = _wb(tmp_path / f"{name}.xlsx", CASES[name])
    split = lambda t: [line.split() for line in t.splitlines()]  # noqa: E731
    assert split(render_check.render_approx(f)) == split(render_check.render_patched(f))


def test_approximation_without_pandas_is_used(monkeypatch, tmp_path):
    monkeypatch.setattr(render_check, "render_patched", lambda p: None)
    f = _wb(tmp_path / "m.xlsx", CASES["mixed"])
    _, text, renderer = render_check.check(f)
    assert "openpyxl" in renderer and "199540800" in text and "0.004" in text


# ── round 3 code red team (R3-CD-17, R3-CD-21) ───────────────────────────────────

@pytest.mark.parametrize("hdr", [("Cuenta", "Débito", "Crédito"), ("Cuenta", "Valor débito", "Valor crédito"),
                                 ("Cuenta", "Db", "Cr"), ("Cuenta", "DEBE", "HABER"), ("Cuenta", "Débitos ($)", "Créditos ($)")])
def test_block_layout_is_flagged_with_other_header_spellings(tmp_path, hdr):
    rows = [["Nota de ajuste 1"], list(hdr), ["53059501", 1000, None], [],
            ["Nota de ajuste 2"], list(hdr), ["11100501", None, 1000]]
    assert render_check.debit_credit_only_in_data(_wb(tmp_path / "n.xlsx", rows)) == ["Hoja (rows 2, 6)"]


@pytest.mark.parametrize("rows", [
    [["Concepto", "Valor"], ["Nota crédito y débito automático del mes", 5], ["Naturaleza débito o crédito", 1]],
    [["Código", "Naturaleza"], ["11100501", "Débito o crédito"]],
    [["Cuenta", "Valor débito", "Valor crédito"], ["53059501", 1000, None]],     # header on top: fine
])
def test_word_matching_does_not_flag_prose_or_a_top_header(tmp_path, rows):
    assert render_check.debit_credit_only_in_data(_wb(tmp_path / "p.xlsx", rows)) == []


def test_cli_finds_upper_case_suffixes(tmp_path, capsys):
    d = tmp_path / "output"; d.mkdir()
    _wb(d / "conciliacion.XLSX", [["Concepto", "Valor"], ["Saldo", 1]])
    assert render_check.main([str(d)]) == 0
    assert "conciliacion.XLSX" in capsys.readouterr().out


def test_cli_reports_a_corrupt_workbook_and_checks_the_rest(tmp_path, capsys):
    d = tmp_path / "output"; d.mkdir()
    (d / "roto.xlsx").write_bytes(b"not a zip")
    _wb(d / "bueno.xlsx", [["Concepto", "Valor"], ["Saldo", 1]])
    assert render_check.main([str(d)]) == 1
    out = capsys.readouterr().out
    assert "[ERROR]" in out and "roto.xlsx" in out and "[ok]" in out and "bueno.xlsx" in out


def test_cli_fails_on_a_missing_path(tmp_path, capsys):
    good = _wb(tmp_path / "ok.xlsx", [["Concepto", "Valor"], ["Saldo", 1]])
    assert render_check.main([str(tmp_path / "no-such-dir"), str(good)]) == 2
    assert "no-such-dir" in capsys.readouterr().err
