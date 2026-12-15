"""Judge-validation tooling: the sheet must be blind, and the gates are per task.

Includes a regression test for each finding of the adversarial review."""

import csv
import json
import os
import zipfile

import docx
import numpy as np
import openpyxl
import pytest

from conftest import VAT_TASK, make_run
from tabco import agreement

CLOSE_TASK = "financial-close/conciliar-bancos-y-ajustar-cierre-mensual/escenario-01"


def _criteria(task):
    return [c["id"] for c in json.loads((agreement.TASKS_DIR / task / "task.json").read_text(encoding="utf-8"))["criteria"]]


def _results(tmp_path, runs_per_cfg=2):
    res = tmp_path / "results"
    for task in (VAT_TASK, CLOSE_TASK):
        v = {c: "pass" for c in _criteria(task)}
        for cfg in ("secret-model-alpha", "secret-model-beta"):
            for i in range(runs_per_cfg):
                run = make_run(res, task, cfg, f"2027010{i + 1}-000001", {"j1": v, "j2": v})
                d = docx.Document(); d.add_paragraph("Memorando")
                d.core_properties.author = "Claude Opus"
                d.core_properties.last_modified_by = "secret-model-alpha"
                d.save(run / "output" / "memorando-cambio-de-control.docx")
                wb = openpyxl.Workbook(); wb.properties.creator = "OpenAI GPT-4o"
                wb.save(run / "output" / "matriz-consentimientos.xlsx")
    alpha = res / VAT_TASK / "secret-model-alpha" / "20270101-000001" / "output"
    (alpha / "nota.txt").write_text("Preparado por Claude para la socia.")
    (alpha / "borrador_gpt-4o.txt").write_text("sin nombres")
    os.utime(alpha / "nota.txt", (1800000000, 1800000000))
    return res


def _export(tmp_path, res, per_task=2):
    return agreement.export_sheet(res, tmp_path / "compartir" / "hoja.csv", per_task=per_task)


# ── blinding ───────────────────────────────────────────────────────

def test_sheet_paths_and_file_metadata_do_not_reveal_the_model(tmp_path):
    res = _results(tmp_path)
    s = _export(tmp_path, res)
    share = s["sheet"].parent
    files = [p for p in share.rglob("*") if p.is_file()]
    blob = s["sheet"].read_text(encoding="utf-8") + "\n".join(str(p) for p in files)
    for leak in ("secret-model", "20270101", "20270102", str(res)):
        assert leak not in blob, leak
    assert not list(share.rglob("*.key.csv")) and res in s["key"].parents
    # file dates are reset, so run dates cannot be compared
    assert {int(p.stat().st_mtime) for p in share.joinpath("hoja-entregables").rglob("*")} == {agreement.FIXED_TIME}
    # Office metadata is reset
    for f in files:
        if f.suffix in {".docx", ".xlsx"}:
            with zipfile.ZipFile(f) as z:
                props = z.read("docProps/core.xml") + z.read("docProps/app.xml")
            assert b"Claude" not in props and b"OpenAI" not in props and b"secret" not in props, f
    # and the neutralised files still open
    for f in files:
        if f.suffix == ".docx":
            assert docx.Document(str(f)).paragraphs[0].text == "Memorando"
        if f.suffix == ".xlsx":
            assert openpyxl.load_workbook(f).sheetnames


def test_key_lists_both_models_and_sample_is_spread(tmp_path):
    s = _export(tmp_path, _results(tmp_path))
    key = list(csv.DictReader(s["key"].open(encoding="utf-8")))
    assert len(key) == 4
    for task in (VAT_TASK, CLOSE_TASK):
        assert {k["config"] for k in key if k["task"] == task} == {"secret-model-alpha", "secret-model-beta"}


def test_self_identifying_names_and_contents_are_flagged(tmp_path):
    s = _export(tmp_path, _results(tmp_path), per_task=4)
    w = "\n".join(s["warnings"])
    assert "nota.txt mentions ['Claude']" in w
    assert "borrador_gpt-4o.txt mentions ['gpt-4o']" in w


@pytest.mark.parametrize("text,hit", [
    ("Preparado por GPT-4o", True), ("modelo o3-mini", True), ("Claude Sonnet 4.5", True),
    ("Opus", True), ("Llama 3.1 70B", True), ("Fable", True),
    ("La sociedad se llama Logística Altiplano", False), ("el opúsculo", False), ("o sea", False),
])
def test_model_name_pattern(text, hit):
    assert bool(agreement.MODEL_NAME_PATTERN.search(text)) is hit


def test_unreadable_deliverable_is_flagged_not_fatal(tmp_path):
    res = _results(tmp_path)
    for run in res.rglob("output"):
        (run / "roto.docx").write_text("no es un zip")
    s = _export(tmp_path, res)
    assert any("roto.docx" in w and "check by hand" in w for w in s["warnings"])


def test_single_config_and_too_few_runs_warn(tmp_path):
    res = tmp_path / "results"
    v = {c: "pass" for c in _criteria(VAT_TASK)}
    make_run(res, VAT_TASK, "only-model", "t1", {"j1": v})
    make_run(res, VAT_TASK, "only-model", "t2", {"j1": v})
    s = _export(tmp_path, res, per_task=4)
    w = "\n".join(s["warnings"])
    assert "1 model config" in w and "only 2 completed run(s), 4 requested" in w


def test_export_refuses_unsafe_locations_and_overwrites(tmp_path):
    res = _results(tmp_path)
    with pytest.raises(ValueError, match="inside the results folder"):
        agreement.export_sheet(res, res / "hoja.csv")
    with pytest.raises(ValueError, match="private key would end up"):
        agreement.export_sheet(res, tmp_path / "hoja.csv")   # results/ sits inside the shared folder
    _export(tmp_path, res)
    with pytest.raises(FileExistsError):
        _export(tmp_path, res)


def test_failed_export_leaves_nothing_behind_and_can_be_retried(tmp_path):
    res = _results(tmp_path)
    v = {"C-001": "pass"}
    make_run(res, "area/sin-task-json/escenario-01", "m", "ts", {"j1": v})
    share = tmp_path / "compartir"
    with pytest.raises(FileNotFoundError):
        agreement.export_sheet(res, share / "hoja.csv")
    assert not share.exists() or not any(share.iterdir())
    assert not (res / "_blind_keys").exists() or not any((res / "_blind_keys").iterdir())


def test_judges_csv_uses_the_same_blinded_ids(tmp_path):
    res = _results(tmp_path)
    s = _export(tmp_path, res, per_task=1)
    jc = tmp_path / "jueces.csv"
    n = agreement.judges_to_csv(res, jc, s["key"])
    sheet_ids = {r["item_id"] for r in csv.DictReader(s["sheet"].open(encoding="utf-8"))}
    judge_ids = {r["item_id"] for r in csv.DictReader(jc.open(encoding="utf-8"))}
    assert judge_ids == sheet_ids and n == 2 * len(sheet_ids)
    assert "secret-model" not in jc.read_text(encoding="utf-8")


def test_malformed_item_ids_are_rejected():
    with pytest.raises(ValueError, match="malformed item_id"):
        agreement._parts("solo::dos")
    assert agreement._parts("a/b::C-001::ff00") == ("a/b", "C-001", "ff00")


# ── graders' CSVs ──────────────────────────────────────────────────

def _write(p, text, encoding="utf-8"):
    p.write_bytes(text.encode(encoding))
    return p


def test_excel_spanish_locale_csvs_are_read(tmp_path):
    body = "item_id;rater;verdict\nt::C-001::r1;ab1;Aprobado\nt::C-002::r1;ab1;No cumple\nt::C-003::r1;ab1;PASA\n"
    for enc in ("utf-8-sig", "cp1252"):
        t = agreement.load_long([_write(tmp_path / f"{enc}.csv", body.replace("ab1", "contadora-é"), enc)])
        assert {k: v["contadora-é"] for k, v in t.items()} == {"t::C-001::r1": 1, "t::C-002::r1": 0, "t::C-003::r1": 1}


def test_unusable_rows_fail_loudly(tmp_path):
    p = _write(tmp_path / "a.csv", "item_id,rater,verdict\nt::C-001::r1,ab1,quizás\nt::C-002::r1,,pass\n")
    with pytest.raises(ValueError) as e:
        agreement.load_long([p])
    assert "unreadable verdict 'quizás'" in str(e.value) and "verdict without a rater" in str(e.value)
    with pytest.raises(ValueError, match="needs 'item_id' and 'verdict'"):
        agreement.load_long([_write(tmp_path / "b.csv", "id|veredicto\nx|pass\n")])


def test_rater_can_be_given_per_file_and_blank_rows_are_reported(tmp_path):
    p = _write(tmp_path / "a.csv", "item_id,rater,verdict\nt::C-001::r1,,pass\nt::C-002::r1,,\n")
    problems = []
    t = agreement.load_long([("contadora-1", p)], problems=problems)
    assert t == {"t::C-001::r1": {"contadora-1": 1}} and "1 row(s) with no verdict" in problems[0]


# ── per-task gates ─────────────────────────────────────────────────

def _table(spec, runs=4):
    """spec: {task: {criterion: [(gold, judge_verdict) per run]}} with two agreeing experts."""
    t = {}
    for task, crits in spec.items():
        for crit, pairs in crits.items():
            for r, (gold, jv) in enumerate(pairs):
                t[f"{task}::{crit}::run{r}"] = {"contadora-1": gold, "contador-2": gold, "judge:m": jv}
    return t


def _clean(n_crit=20, runs=4, fail_every=3):
    return {f"C-{i:03d}": [((0 if i % fail_every == 0 else 1),) * 2] * runs for i in range(1, n_crit + 1)}


def test_clean_task_with_four_runs_is_publishable():
    rep = agreement.report(_table({"t": _clean()}))
    assert rep["publishable_tasks"] == ["t"], rep["per_task"]["t"]["gates"]


def test_two_runs_cannot_satisfy_the_criterion_gate():
    rep = agreement.report(_table({"t": _clean(runs=2)}))
    g = rep["per_task"]["t"]["gates"]
    assert g["criteria"] is None and rep["publishable_tasks"] == []


def test_judge_wrong_on_one_criterion_in_every_run_is_caught():
    spec = _clean(n_crit=40)
    spec["C-010"] = [(0, 1)] * 4          # judge passes what experts fail, every run
    rep = agreement.report(_table({"t": spec}))
    blk = rep["per_task"]["t"]
    assert blk["criteria_to_rewrite"][0]["criterion"] == "t::C-010"
    assert blk["gates"]["criteria"] is False and rep["blocked_tasks"] == ["t"]


def test_a_bad_judge_cannot_hide_behind_a_good_one():
    spec = _clean(n_crit=40)
    t = _table({"t": spec})
    for k, v in t.items():
        v["judge:bueno"] = v["judge:m"]
        if "::C-010::" in k and k.endswith(("run0", "run1")):
            v["judge:m"] = 1 - v["judge:m"]   # judge m wrong 50% on C-010; the other judge never
    rep = agreement.report(t)
    flagged = rep["per_task"]["t"]["criteria_to_rewrite"]
    assert flagged == [{"criterion": "t::C-010", "judge": "judge:m", "n": 4, "disagreement": 0.5}]


def test_gates_are_applied_per_task_not_to_the_pool():
    good = _clean(n_crit=60)
    bad = _clean(n_crit=12)
    bad["C-003"] = [(0, 1)] * 2 + [(0, 0)] * 2   # 2 false passes among few expert fails
    rep = agreement.report(_table({"tarea-buena": good, "tarea-mala": bad}))
    assert rep["publishable_tasks"] == ["tarea-buena"] and rep["blocked_tasks"] == ["tarea-mala"]
    assert rep["per_task"]["tarea-mala"]["gates"]["judges"]["judge:m"]["false_pass"] is False
    assert rep["pooled"]["judges"]["judge:m"]["false_pass_rate"] < agreement.GATE_FALSE_PASS_MAX * 2


def test_false_pass_is_undefined_not_zero_when_experts_fail_nothing():
    rep = agreement.report(_table({"todo-pasa": {f"C-{i:03d}": [(1, 1)] * 4 for i in range(1, 6)}}))
    j = rep["per_task"]["todo-pasa"]["judges"]["judge:m"]
    assert j["false_pass_rate"] is None and j["n_expert_fail"] == 0
    assert rep["per_task"]["todo-pasa"]["gates"]["judges"]["judge:m"]["false_pass"] is None
    assert rep["publishable_tasks"] == []


# ── intervals ──────────────────────────────────────────────────────

def test_no_interval_within_a_task_or_with_few_tasks():
    rep = agreement.report(_table({"t": _clean()}))
    assert rep["per_task"]["t"]["judges"]["judge:m"]["ac1_ci95"] is None
    assert rep["pooled"]["judges"]["judge:m"]["ac1_ci95"] is None   # 1 task < 30


def test_pooled_interval_from_thirty_tasks():
    spec = {f"t{i:02d}": _clean(n_crit=8) for i in range(30)}
    for i in range(0, 30, 3):                       # judge errs on one verdict in every third task
        spec[f"t{i:02d}"]["C-001"] = [(1, 0)] + [(1, 1)] * 3
    rep = agreement.report(_table(spec))
    j = rep["pooled"]["judges"]["judge:m"]
    lo, hi = j["ac1_ci95"]
    assert j["n_tasks"] == 30 and lo < j["ac1"] < hi < 1


def test_cluster_bootstrap_resamples_clusters():
    a = np.array([1, 0] * 30); b = np.concatenate([np.array([1, 0] * 15), np.array([0, 1] * 15)])
    lo_c, hi_c = agreement._boot(a, b, agreement.gwet_ac1, np.repeat(np.arange(6), 10), min_clusters=2)
    lo_i, hi_i = agreement._boot(a, b, agreement.gwet_ac1, np.arange(60), min_clusters=2)
    assert hi_c - lo_c > hi_i - lo_i
    assert agreement._boot(a, b, agreement.gwet_ac1, np.zeros(60), min_clusters=2) is None
    # default: no interval below 30 clusters; never a zero-width one
    assert agreement._boot(a, b, agreement.gwet_ac1, np.repeat(np.arange(6), 10)) is None
    same = np.array([1, 0, 1] * 40)
    assert agreement._boot(same, same.copy(), agreement.gwet_ac1, np.repeat(np.arange(40), 3)) is None


# ── adversarial review, round 2 ────────────────────────────────────

def test_symlinks_in_output_are_never_followed(tmp_path):
    res = _results(tmp_path)
    secret = tmp_path / "secreto.env"
    secret.write_text("ANTHROPIC_API_KEY=sk-ant-PRUEBA-NO-REAL")
    out_dirs = sorted(res.rglob("output"))
    (out_dirs[0] / "anexo.txt").symlink_to(secret)
    (out_dirs[0] / "carpeta").symlink_to(tmp_path, target_is_directory=True)
    s = _export(tmp_path, res, per_task=4)
    shared = [p for p in s["sheet"].parent.rglob("*")]
    assert not any(p.name in {"anexo.txt", "carpeta"} for p in shared)
    assert not any("sk-ant" in p.read_text(errors="ignore") for p in shared if p.is_file())
    assert sum("symbolic link" in w for w in s["warnings"]) == 2


def test_credentials_in_deliverables_are_flagged(tmp_path):
    res = _results(tmp_path)
    (sorted(res.rglob("output"))[0] / "notas.txt").write_text("usar OPENAI_API_KEY=sk-proj-abc123def456ghi789")
    s = _export(tmp_path, res, per_task=4)
    assert any("credential" in w for w in s["warnings"])


def test_criterion_with_no_usable_expert_verdict_blocks():
    # experts split on C-001 in every run: no consensus item, so no evidence about the judge there
    spec = _clean(n_crit=20)
    t = _table({"t": spec})
    for k, v in t.items():
        if "::C-001::" in k:
            v["contadora-1"], v["contador-2"] = 1, 0
    rep = agreement.report(t)
    g = rep["per_task"]["t"]["gates"]
    assert "t::C-001" in rep["per_task"]["t"]["criteria_with_too_few_verdicts"]
    assert g["criteria"] is None and rep["publishable_tasks"] == []


def test_same_file_twice_and_conflicting_rows_are_refused(tmp_path):
    p = _write(tmp_path / "a.csv", "item_id,rater,verdict\nt::C-001::r1,,pass\n")
    with pytest.raises(ValueError, match="given more than once"):
        agreement.load_long([("ana", p), ("beto", p)])
    q = _write(tmp_path / "b.csv", "item_id,rater,verdict\nt::C-001::r1,ana,pass\nt::C-001::r1,ana,fail\n")
    with pytest.raises(ValueError, match="conflicting"):
        agreement.load_long([q])


def test_item_ids_with_extra_separators_are_refused():
    with pytest.raises(ValueError, match="malformed item_id"):
        agreement._parts("a::b::c::d")


def test_dates_and_authors_inside_files_are_scrubbed(tmp_path):
    import shutil as _sh
    import struct
    import subprocess
    import zlib
    from email.message import EmailMessage

    res = _results(tmp_path)
    out = sorted(res.rglob("output"))[0]
    # docx with a tracked-change/comment author and date
    d = docx.Document(); run = d.add_paragraph().add_run("texto")
    d.add_comment(run, text="revisar", author="Claude", initials="CL")
    d.save(out / "con-comentario.docx")
    # .eml with run-identifying headers
    m = EmailMessage(); m["From"] = "a@firma.example"; m["To"] = "b@firma.example"; m["Subject"] = "x"
    m["Date"] = "Mon, 01 Mar 2027 10:00:00 -0500"; m["Message-ID"] = "<run-20270301@host>"
    m["X-Mailer"] = "agent-sonnet"; m.set_content("cuerpo")
    (out / "correo.eml").write_bytes(bytes(m))
    # ODF text document: mimetype first and stored, meta.xml naming the model
    with zipfile.ZipFile(out / "nota.odt", "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/vnd.oasis.opendocument.text", zipfile.ZIP_STORED)
        z.writestr("meta.xml", "<office:document-meta><office:meta><meta:generator>Claude</meta:generator>"
                               "<dc:creator>Claude</dc:creator></office:meta></office:document-meta>")
        z.writestr("content.xml", "<office:document-content/>")
    # PNG with a compressed text chunk naming the model
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
           + chunk(b"zTXt", b"Software\x00\x00" + zlib.compress(b"GPT-4o")) + chunk(b"IDAT", zlib.compress(b"\x00\x00"))
           + chunk(b"IEND", b""))
    (out / "grafico.png").write_bytes(png)

    s = _export(tmp_path, res, per_task=4)
    shared = s["sheet"].parent / "hoja-entregables"
    for f in shared.rglob("con-comentario.docx"):
        with zipfile.ZipFile(f) as z:
            comments = z.read("word/comments.xml")
        assert b"Claude" not in comments and b"CL" not in comments and b"2020-01-01" in comments
        assert docx.Document(str(f)).paragraphs
        if _sh.which("pandoc"):
            assert subprocess.run(["pandoc", str(f), "-t", "plain"], capture_output=True).returncode == 0
    for f in shared.rglob("correo.eml"):
        raw = f.read_bytes()
        assert b"2027" not in raw and b"run-2027" not in raw and b"agent-sonnet" not in raw
    for f in shared.rglob("nota.odt"):
        with zipfile.ZipFile(f) as z:
            info = z.infolist()
            assert info[0].filename == "mimetype" and info[0].compress_type == zipfile.ZIP_STORED
            assert b"Claude" not in z.read("meta.xml")
    for f in shared.rglob("grafico.png"):
        assert b"zTXt" not in f.read_bytes() and f.read_bytes().endswith(chunk(b"IEND", b""))
    # all OOXML containers use one entry order: [Content_Types].xml then sorted
    for f in shared.rglob("*.docx"):
        names = zipfile.ZipFile(f).namelist()
        assert names[0] == "[Content_Types].xml" and names[1:] == sorted(names[1:])


def test_unneutralised_types_are_flagged(tmp_path):
    res = _results(tmp_path)
    (sorted(res.rglob("output"))[0] / "anexo.pdf").write_bytes(b"%PDF-1.4\n%%EOF")
    s = _export(tmp_path, res, per_task=4)
    assert any("anexo.pdf" in w and "not neutralised" in w for w in s["warnings"])


# ── adversarial review, round 3 ────────────────────────────────────

def test_no_judge_means_nothing_is_publishable(tmp_path):
    t = _table({"t": _clean()})
    for v in t.values():
        del v["judge:m"]
    rep = agreement.report(t)
    assert rep["publishable_tasks"] == [] and rep["per_task"]["t"]["gates"]["judges"] is None
    p = _write(tmp_path / "a.csv", "item_id,rater,verdict\n" + "\n".join(
        f"{k},{r},{'pass' if v[r] else 'fail'}" for k, v in t.items() for r in v))
    assert agreement.main(["report", str(p)]) == 2


def test_a_judge_without_the_prefix_is_not_taken_for_a_expert():
    t = _table({"t": _clean()})
    for v in t.values():
        v["gpt-judge"] = v.pop("judge:m")
    with pytest.raises(ValueError, match="look like a judge"):
        agreement.report(t)


def test_symlinked_output_folder_is_not_followed(tmp_path):
    res = _results(tmp_path)
    secret_dir = tmp_path / "host"; secret_dir.mkdir()
    (secret_dir / "secreto.txt").write_text("ANTHROPIC_API_KEY=sk-ant-PRUEBA-NO-REAL")
    out = sorted(res.rglob("output"))[0]
    _sh_rm = __import__("shutil").rmtree; _sh_rm(out)
    out.symlink_to(secret_dir, target_is_directory=True)
    s = _export(tmp_path, res, per_task=4)
    shared = [p for p in s["sheet"].parent.rglob("*") if p.is_file()]
    assert not any("sk-ant" in p.read_text(errors="ignore") for p in shared)
    assert any("output/ is a symbolic link" in w for w in s["warnings"])
