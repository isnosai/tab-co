"""Round 5 adversarial verifier, tooling findings R5-V-08 to -13 and R5-V-16 (reviews/adversarial/,
round 5). One block per finding; each block has at least one test that fails on the round 4 code.

Synthetic data only: identifiers carry the 0000 block unless the test needs a real-looking one to be
caught, e-mail domains are reserved unless the test needs one to be flagged, and real bank names
appear only as denylist inputs."""

import json
import os
import subprocess
import sys
import zipfile

import docx
import openpyxl
import pytest

from conftest import CLOSE_TASK, ROOT, TASKS, VAT_TASK, make_run, write_record
from tabco import REPO_ROOT, checkout_guard, failures, results
from tabco.pii import load_denylist, scan_text, wrong_nit_check_digits
from tabco.results import load_results, scan_results
from tabco.textio import extract_text
from tabco.validate import RegistryError, load_registry


def _denied(text):
    return {f.value for f in scan_text(text, load_denylist()) if f.kind == "denylisted_organization"}


def _cli(module, *args, cwd=None):
    return subprocess.run([sys.executable, "-m", module, *map(str, args)], capture_output=True, text=True, cwd=cwd)


# ── R5-V-08: an entry's own dots count; "Banco AV. Villas" is caught again ─────────────────────

@pytest.mark.parametrize("text", [
    "Banco AV. Villas",                 # caught before round 4 (regression)
    "BANCO AV. VILLAS", "Banco Av. Villas", "BCO. AV. VILLAS", "BCO AV. VILLAS",   # also regressions
    "AV. VILLAS", "PAGO PSE AV. VILLAS", "TRANSF AV.VILLAS", "A.V. Villas", "A.V. VILLAS",
    "un crédito con AV. Villas de la sucursal Chapinero", "AV. VILLAS DE 50 MILLONES",
])
def test_dotted_forms_of_av_villas_are_denylisted(text):
    assert _denied(text), text


@pytest.mark.parametrize("text", [
    "av. Boyacá", "AV. BOYACÁ # 12-34", "la avenida Villas del Prado", "villas", "las villas del parque",
    "Dirección: Av. Villas de Granada # 10-20, Bogotá", "AV. VILLAS DE GRANADA 10-20",   # round 3 guard cases
    "la av. villas de granada",
])
def test_ordinary_spanish_and_addresses_with_av_and_villas_stay_clean(text):
    assert not _denied(text), text


@pytest.mark.parametrize("text", ["Protección, S.A.", "Positiva, S.A.", "Claro, S.A."])
def test_a_comma_before_the_entrys_legal_form_still_separates(text):
    # Before round 4 any comma separated the words of a name; round 4 dropped it everywhere. A comma
    # before the abbreviation the entry writes with dots ("S.A.") is the legal-form style, not a list.
    assert _denied(text), text


@pytest.mark.parametrize("text", ["los seguros. Bolívar y Quindío", "seguros, Bolívar", "el grupo, éxito total",
                                  "quedó claro. S.A. de C.V.", "Banco, de Occidente"])
def test_dots_and_commas_between_whole_words_still_do_not_join_a_name(text):
    assert not _denied(text), text


# ── R5-V-09: a NIT list without a space; "N.I.T" and "R.U.T" without the final dot ─────────────

@pytest.mark.parametrize("text,bad", [
    ("NITs 900.000.388-9,900.000.731-0 y otros", "900.000.388-9"),       # the first NIT (regression)
    ("NITs 900.000.731-0,900.000.388-9 y otros", "900.000.388-9"),
    ("NIT 900000388-9,900000731-0", "900000388-9"),
])
def test_every_nit_of_a_comma_list_gets_its_check_digit_tested(text, bad):
    assert [f.value for f in wrong_nit_check_digits(text) if bad in f.value], text


@pytest.mark.parametrize("text", ["rango 1.000.000-2,5 %", "NIT 900.000.731-0,5", "NIT 900.000.731-0,25 %",
                                  "NITs 900.000.731-0,900.000.388-7"])
def test_a_decimal_comma_after_a_check_digit_is_still_not_a_list(text):
    assert wrong_nit_check_digits(text) == [], text


@pytest.mark.parametrize("text", ["N.I.T: 830123456-4", "N.I.T 830123456-4", "R.U.T 830.123.456-4",
                                  "R.U.T: 830123456-4", "N. I. T 830.123.456-4"])
def test_dotted_nit_keywords_without_the_final_dot_need_the_0000_block(text):
    assert "identifier_not_fictitious" in {f.kind for f in scan_text(text, [])}, text


@pytest.mark.parametrize("text", ["N.I.T 900000388-9", "N.I.T: 900.000.388 9", "R.U.T 900000388-9"])
def test_dotted_nit_keywords_without_the_final_dot_get_the_check_digit_test(text):
    assert wrong_nit_check_digits(text), text


@pytest.mark.parametrize("text", ["el N.I.T de la compañía figura en el RUT", "N.I.T: 900.000.388-7",
                                  "R.U.T actualizado en 2026", "n.i.t.a. 830123456-4", "la unidad tributaria 2026"])
def test_dotted_nit_keywords_without_the_final_dot_add_no_false_positives(text):
    assert not [f for f in scan_text(text, []) + wrong_nit_check_digits(text)], text


# ── R5-V-10: "Saldo Cr" and "Mov. Cr" are credit headers again ─────────────────────────────────

@pytest.mark.parametrize("row,header", [
    (["Cuenta", "Saldo Db", "Saldo Cr"], True), (["Cuenta", "Mov. Db", "Mov. Cr"], True),
    (["Cuenta", "Mov Db", "Mov Cr"], True), (["Cuenta", "Saldo debe", "Saldo haber"], True),
    (["13050501", "Clientes", "Crédito", "Debe confirmarse"], False),            # R4-V-28 stays
    (["Proveedor", "Cr. 7 # 45-20", "Débito"], False), (["Saldo Db", "Saldo Cr. 7 # 45-20"], False),
])
def test_saldo_and_mov_headers_are_debit_credit_labels(row, header):
    from tabco import render_check
    assert render_check._is_dc_header(row) is header


def test_a_saldo_db_cr_header_below_a_title_row_is_a_block_layout(tmp_path):
    from tabco import render_check
    p = tmp_path / "b.xlsx"
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Balance"
    for r in (["Balance de prueba a 30-nov-2026", None, None], ["Cuenta", "Saldo Db", "Saldo Cr"], ["11100501", 1000, None]):
        ws.append(r)
    wb.save(p)
    assert render_check.debit_credit_only_in_data(p) == ["Balance (rows 2)"]


# ── R5-V-11: user ids in word/people.xml and ppt/authors.xml are read ──────────────────────────

def _docx_with_people(path, user_id):
    base = path.with_suffix(".base.docx")
    d = docx.Document(); d.add_paragraph("Memorando de cierre"); d.save(base)
    people = ('<w15:people xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml">'
              '<w15:person w15:author="Revisora"><w15:presenceInfo w15:providerId="AD" '
              f'w15:userId="S::{user_id}::4f1c"/></w15:person></w15:people>')
    with zipfile.ZipFile(base) as zin, zipfile.ZipFile(path, "w") as zout:
        for n in zin.namelist():
            zout.writestr(n, zin.read(n))
        zout.writestr("word/people.xml", people)
    return path


def _pptx_with_authors(path, user_id):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("ppt/slides/slide1.xml", "<p:sld><a:p><a:r><a:t>Cierre</a:t></a:r></a:p></p:sld>")
        z.writestr("ppt/authors.xml", '<p188:authorLst><p188:author id="{0}" name="Revisora" initials="R" '
                                      f'userId="{user_id}" providerId="AD"/></p188:authorLst>')
    return path


@pytest.mark.parametrize("make", [_docx_with_people, _pptx_with_authors])
def test_author_user_ids_are_extracted_and_scanned(tmp_path, make):
    suffix = ".docx" if make is _docx_with_people else ".pptx"
    assert "revisora@firma.example" in extract_text(make(tmp_path / f"r{suffix}", "revisora@firma.example"))
    flagged = make(tmp_path / f"f{suffix}", "revisora@gmail.com")
    assert "email_domain_not_reserved" in {f.kind for f in scan_text(extract_text(flagged), [])}


# ── R5-V-12: an all-decimal person_id; T.P. numbers without a keyword in the note ──────────────

def _registry(tmp_path, **entry):
    f = tmp_path / "reviewers.json"
    f.write_text(json.dumps([{"handle": "x-y", "role": "accountant", "person_id": "p-3f9a2c71e4b0d596", **entry}]))
    return f


@pytest.mark.parametrize("pid", ["p-0000000079123456", "p-1234567890123456"])
def test_an_all_decimal_person_id_is_refused(tmp_path, pid):
    with pytest.raises(RegistryError, match="should not be valid"):
        load_registry(_registry(tmp_path, person_id=pid))


@pytest.mark.parametrize("pid", ["p-1234567890abcdef", "p-0000000079a23456", "p-" + "a" * 16])
def test_hex_person_ids_with_a_letter_still_load(tmp_path, pid):
    assert load_registry(_registry(tmp_path, person_id=pid))[0]["person_id"] == pid


@pytest.mark.parametrize("note", ["verificada en la JCC con el número 123456-T", "tarjeta 000.041-T verificada",
                                  "verificada con 79.123.456", "registro 79123456 consultado"])
def test_identifier_numbers_without_a_keyword_in_the_note_are_refused(tmp_path, note):
    with pytest.raises(RegistryError, match="note of 'x-y' contains identifier_number"):
        load_registry(_registry(tmp_path, note=note))


@pytest.mark.parametrize("note", ["T.P. verificada en la JCC el 2027-01-10", "verificada el 10 de enero de 2027",
                                  "contadora con 12 años de experiencia; revisó 2 tareas en 2026"])
def test_clean_notes_still_load(tmp_path, note):
    assert load_registry(_registry(tmp_path, note=note))[0]["note"] == note


def test_the_schema_describes_what_the_note_scan_does():
    desc = json.loads((REPO_ROOT / "schemas" / "reviewers.schema.json").read_text(encoding="utf-8"))["description"]
    assert "123456-T" in desc and "six or more digits" in desc and "16 decimal digits is refused" in desc


# ── R5-V-13: pytest warns when it tests another checkout's tabco; the guard's condition is documented

def test_pytest_in_another_checkout_warns(tmp_path):
    copy = tmp_path / "copia" / "tab-co"
    (copy / "tests").mkdir(parents=True)
    (copy / "pyproject.toml").write_text((ROOT / "pyproject.toml").read_text(encoding="utf-8"), encoding="utf-8")
    (copy / "tests" / "conftest.py").write_text((ROOT / "tests" / "conftest.py").read_text(encoding="utf-8"),
                                                encoding="utf-8")
    (copy / "tests" / "test_x.py").write_text("def test_x():\n    pass\n", encoding="utf-8")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    # run from outside any checkout: the conftest names its own checkout, so the cwd does not matter
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(copy / "tests" / "test_x.py")],
                       capture_output=True, text=True, cwd=tmp_path, env=env)
    out = p.stdout + p.stderr
    assert p.returncode == 0, out                                     # warn, never refuse
    assert "WARNING: pytest:" in out and str(copy) in out and str(REPO_ROOT) in out


def test_the_guard_acts_only_inside_another_checkout(tmp_path, capsys):
    assert checkout_guard("x", writes=True, cwd=tmp_path) is True and capsys.readouterr().err == ""
    doc = " ".join(checkout_guard.__doc__.split())
    assert "It acts only then" in doc and "outside every TAB-CO checkout" in doc
    methodology = " ".join((REPO_ROOT / "docs" / "methodology.md").read_text(encoding="utf-8").split())
    section_3_5 = methodology.split("### 3.5", 1)[1].split("### 3.6", 1)[0]
    assert "only when the current directory is inside another TAB-CO checkout" in methodology
    assert "only when the current directory is inside another TAB-CO checkout" not in section_3_5


# ── R5-V-16: --task is normalised; the record carries the criteria hash, and pooling checks it ──

@pytest.fixture
def lab_root(tmp_path, monkeypatch):
    pytest.importorskip("lab_core.evaluation.run_eval")
    import anthropic
    import openai

    class NoNet:
        def __init__(self, *a, **k):
            raise RuntimeError("network disabled in tests")

    monkeypatch.setattr(anthropic, "Anthropic", NoNet)
    monkeypatch.setattr(openai, "OpenAI", NoNet)
    monkeypatch.setenv("LAB_ROOT", str(tmp_path))
    # grade.main() calls apply_patch(), which rebinds lab-core attributes: undo it after the test
    from lab_core.evaluation import judge, scoring
    for module, name in ((judge, "anthropic_temperature_body"), (scoring, "_extract_text"),
                         (scoring, "temperature_body")):
        monkeypatch.setattr(module, name, getattr(module, name))
    return tmp_path


def _graded_run(lab_root, monkeypatch, task=VAT_TASK, with_task_json=True):
    """A run of `task` under LAB_ROOT, and a fake run_eval that records its argv and writes scores.json."""
    run = lab_root / "results" / task / "m" / "ts"
    (run / "output").mkdir(parents=True)
    (run / "config.json").write_text(json.dumps({"task": task, "model": "m"}))
    (run / "metrics.json").write_text("{}")
    if with_task_json:
        (lab_root / "tasks" / task).mkdir(parents=True)
        (lab_root / "tasks" / task / "task.json").write_bytes((TASKS / task / "task.json").read_bytes())
    calls = []
    from lab_core.evaluation import run_eval

    def fake():
        calls.append(sys.argv[1:])
        (run / "scores.json").write_text(json.dumps({"task": sys.argv[sys.argv.index("--task") + 1],
                                                     "all_pass": False, "n_criteria": 1}))
    monkeypatch.setattr(run_eval, "main", fake)
    return run, calls


@pytest.mark.parametrize("variant", [VAT_TASK + "/", "tasks/" + VAT_TASK, "tasks/" + VAT_TASK + "/"])
def test_grade_normalises_the_task_before_comparing_it(lab_root, monkeypatch, variant):
    from tabco import grade
    run, calls = _graded_run(lab_root, monkeypatch)
    grade.main(["--run-id", f"{VAT_TASK}/m/ts", "--task", variant])
    assert len(calls) == 1 and calls[0][calls[0].index("--task") + 1] == VAT_TASK   # lab-core gets the plain name
    (r,) = load_results(lab_root / "results")
    assert r.task == VAT_TASK and r.grading is not None                              # not task_mismatch


def test_grade_still_refuses_another_task_after_normalising(lab_root, monkeypatch):
    from tabco import grade
    _, calls = _graded_run(lab_root, monkeypatch)
    with pytest.raises(SystemExit, match="is not the task of run"):
        grade.main(["--run-id", f"{VAT_TASK}/m/ts", "--task", f"tasks/{CLOSE_TASK}/"])
    assert calls == []


def test_grade_records_the_criteria_hash_of_the_task_it_graded(lab_root, monkeypatch):
    from tabco import grade
    run, _ = _graded_run(lab_root, monkeypatch)
    grade.main(["--run-id", f"{VAT_TASK}/m/ts", "--task", VAT_TASK])
    rec = json.loads((run / "grading.json").read_text())
    task = json.loads((TASKS / VAT_TASK / "task.json").read_text(encoding="utf-8"))
    assert rec["criteria_sha256"] == grade.criteria_sha256(task)
    (r,) = load_results(lab_root / "results")
    assert r.criteria_sha256 == rec["criteria_sha256"]


def test_grade_without_a_readable_task_json_records_no_hash_and_warns(lab_root, monkeypatch, capsys):
    from tabco import grade
    run, _ = _graded_run(lab_root, monkeypatch, with_task_json=False)
    grade.main(["--run-id", f"{VAT_TASK}/m/ts", "--task", VAT_TASK])
    assert "criteria_sha256" not in json.loads((run / "grading.json").read_text())
    assert "will not carry a criteria hash" in capsys.readouterr().err


def test_the_criteria_hash_covers_what_the_judge_sees():
    from tabco.grade import criteria_sha256
    task = json.loads((TASKS / VAT_TASK / "task.json").read_text(encoding="utf-8"))
    h = criteria_sha256(task)
    assert len(h) == 64

    def changed(edit):
        t = json.loads(json.dumps(task))
        edit(t)
        return criteria_sha256(t) != h
    assert changed(lambda t: t["criteria"][0].update(match_criteria=t["criteria"][0]["match_criteria"] + " "))
    assert changed(lambda t: t["criteria"][0].update(title=t["criteria"][0]["title"] + "."))
    assert changed(lambda t: t["criteria"][0].update(deliverables=[]))
    assert changed(lambda t: t["criteria"].pop())
    assert changed(lambda t: t.update(title=t["title"] + "."))                     # the judge's task_description
    assert not changed(lambda t: t["criteria"].reverse())                         # order: same rubric
    assert not changed(lambda t: t.update(instructions=t["instructions"] + " "))   # the judge never sees them


def _hash_runs(res, hashes, task="area/a/escenario-01", config="cfg"):
    for i, h in enumerate(hashes):
        run = make_run(res, task, config, f"r{i}", {"j1": {"C-001": "pass"}})
        if h is not None:
            write_record(run, criteria_sha256=h)


def test_summary_refuses_runs_of_one_task_graded_against_different_criteria(tmp_path):
    res = tmp_path / "results"
    _hash_runs(res, ["a" * 64, "b" * 64])
    p = _cli("tabco.stats", "summary", res)
    assert p.returncode == 2 and "different criteria" in p.stderr and "aaaaaaaaaaaa" in p.stderr
    p = _cli("tabco.stats", "summary", res, "--allow-mixed")
    assert p.returncode == 0 and "WARNING: --allow-mixed: pooling runs of one task graded against different" in p.stderr


def test_compare_refuses_configurations_graded_against_different_criteria(tmp_path):
    res = tmp_path / "results"
    _hash_runs(res, ["a" * 64], config="a")
    _hash_runs(res, ["b" * 64], config="b")
    _hash_runs(res, ["a" * 64], config="c")
    p = _cli("tabco.stats", "compare", res, "a", "b")
    assert p.returncode == 2 and "different criteria" in p.stderr and p.stdout == ""
    assert _cli("tabco.stats", "compare", res, "a", "b", "--allow-mixed").returncode == 0
    p = _cli("tabco.stats", "compare", res, "a", "c")
    assert p.returncode == 0 and "criteria" not in p.stderr                     # same rubric: comparable


def test_failures_and_agreement_apply_the_same_criteria_rule(tmp_path, capsys):
    from tabco import agreement
    res = tmp_path / "results"
    v = {c["id"]: "pass" for c in json.loads((TASKS / VAT_TASK / "task.json").read_text(encoding="utf-8"))["criteria"]}
    write_record(make_run(res, VAT_TASK, "cfg-a", "r1", {"j1": v}), criteria_sha256="a" * 64)
    write_record(make_run(res, VAT_TASK, "cfg-b", "r1", {"j1": v}), criteria_sha256="b" * 64)
    assert failures.main([str(res)]) == 2 and "different criteria" in capsys.readouterr().err
    out = tmp_path / "compartir" / "hoja.csv"
    assert agreement.main(["export-sheet", str(res), str(out), "--per-task", "2"]) == 2
    assert "different criteria" in capsys.readouterr().err and not out.exists()


def test_records_without_a_criteria_hash_are_unknown_and_only_warned(tmp_path):
    res = tmp_path / "results"
    _hash_runs(res, ["a" * 64, None])               # one run graded before round 5 (no hash in its record)
    (_, unknown) = results.criteria_hash_report({"cfg": load_results(res)})
    assert unknown == ["cfg: area/a/escenario-01: 1 of 2 run(s)"]
    p = _cli("tabco.stats", "summary", res)
    assert p.returncode == 0 and "cannot check that these runs were graded against the same criteria" in p.stderr


def test_a_malformed_hash_counts_as_unknown(tmp_path):
    res = tmp_path / "results"
    _hash_runs(res, ["a" * 64, "not-a-hash"])
    (a, b) = sorted(load_results(res), key=lambda r: r.timestamp)
    assert a.criteria_sha256 == "a" * 64 and b.criteria_sha256 is None
    assert "cannot check" in results.require_consistent_grading({"cfg": [a, b]})


def test_results_compare_task_names_normalised(tmp_path):
    res = tmp_path / "results"
    run = make_run(res, "area/a/escenario-01", "cfg", "r1", {"j1": {"C-001": "pass"}})
    s = json.loads((run / "scores.json").read_text())
    s["task"] = "tasks/area/a/escenario-01/"          # plain lab-core writes the --task it was given
    (run / "scores.json").write_text(json.dumps(s))
    (run / "config.json").write_text(json.dumps({"task": "area/a/escenario-01/", "model": "cfg"}))
    write_record(run)
    runs, incomplete = scan_results(res)
    assert incomplete == [] and [(r.task, r.config) for r in runs] == [("area/a/escenario-01", "cfg")]


def test_the_changelog_ties_the_criteria_hash_to_cd_33():
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert any("criteria_sha256" in line and "CD-33" in line and "--allow-mixed" in line
               for line in changelog.splitlines() if line.startswith("- **grading**"))
