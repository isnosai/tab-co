"""tabco.grade: lab-core's Claude calls in grading must not receive `temperature`, and .xlsx floats keep
their precision (CHANGELOG, grading patches)."""

import pytest

judge = pytest.importorskip("lab_core.evaluation.judge")
from lab_core.evaluation import scoring  # noqa: E402

_ORIGINAL_EXTRACT = scoring._extract_text
_ORIGINAL_MATCHER_TEMPERATURE = scoring.temperature_body


@pytest.fixture(autouse=True)
def _restore_lab_core(monkeypatch):
    """apply_patch() rebinds lab-core attributes; undo it after every test."""
    monkeypatch.setattr(judge, "anthropic_temperature_body", judge.anthropic_temperature_body)
    monkeypatch.setattr(scoring, "_extract_text", _ORIGINAL_EXTRACT)
    monkeypatch.setattr(scoring, "temperature_body", _ORIGINAL_MATCHER_TEMPERATURE)


def test_patch_removes_temperature_for_claude_judges(monkeypatch):
    from tabco import grade
    monkeypatch.setattr(judge, "anthropic_temperature_body", judge.anthropic_temperature_body)
    assert judge.anthropic_temperature_body("claude-sonnet-4-6", 0.0) == {"temperature": 0.0}  # the 1.4.0 bug
    grade.apply_patch()
    assert judge.anthropic_temperature_body("claude-sonnet-4-6", 0.0) == {}


def test_patch_leaves_agent_adapter_alone(monkeypatch):
    from lab_core.harness.adapters import anthropic as adapter
    from tabco import grade
    monkeypatch.setattr(judge, "anthropic_temperature_body", judge.anthropic_temperature_body)
    grade.apply_patch()
    assert adapter.temperature_body("claude-sonnet-4-6", 0.0) == {"temperature": 0.0}


def test_xlsx_patch_prints_full_precision(monkeypatch, tmp_path):
    pytest.importorskip("pandas")
    openpyxl = pytest.importorskip("openpyxl")
    from tabco import grade
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Conciliación"
    ws.append(["Concepto", "Valor"])
    ws.append(["Saldo según extracto", 179107351.0])
    ws.append(["Tarifa GMF", 0.004])
    ws.append(["Saldo conciliado", 185689111.0])
    path = tmp_path / "c.xlsx"
    wb.save(path)
    before = scoring.read_deliverable_as_text(path)
    assert "e+08" in before  # the lab-core 1.4.0 rendering this patch fixes
    grade.apply_patch()
    after = scoring.read_deliverable_as_text(path)
    assert "=== Sheet: Conciliación ===" in after
    assert "179107351" in after and "185689111" in after and "0.004" in after and "e+0" not in after
    grade.apply_patch()  # idempotent
    assert scoring.read_deliverable_as_text(path) == after


def test_patch_removes_temperature_from_the_deliverable_matcher(monkeypatch, tmp_path):
    # R2-CD-02: lab-core's second Claude call (matching deliverables by content) must not send
    # temperature either; a 400 there is swallowed and every criterion on the file fails.
    from tabco import grade
    monkeypatch.setattr(scoring, "temperature_body", scoring.temperature_body)
    sent = []

    class FakeMessages:
        def create(self, **kwargs):
            sent.append(kwargs.get("extra_body"))
            raise RuntimeError("stop after recording the request")

    class FakeClient:
        messages = FakeMessages()

    monkeypatch.setattr(scoring.anthropic, "Anthropic", lambda *a, **k: FakeClient())
    for name in ("Libro1.xlsx", "Libro2.xlsx"):
        (tmp_path / name).write_bytes(b"")
    expected = {"conciliacion.xlsx": "conciliacion-bancaria-noviembre-2026.xlsx"}
    scoring._llm_match_deliverables(expected, ["Libro1.xlsx", "Libro2.xlsx"], tmp_path)
    assert sent == [{"temperature": 0.0}]  # the lab-core 1.4.0 request
    grade.apply_patch()
    scoring._llm_match_deliverables(expected, ["Libro1.xlsx", "Libro2.xlsx"], tmp_path)
    assert sent[-1] == {}


def test_grading_record_lists_every_patch(tmp_path):
    import json
    from tabco import grade
    run = tmp_path / "t/cfg/20261213-120000"
    run.mkdir(parents=True)
    (run / "scores.json").write_text('{"all_pass": true}')
    out = grade.write_grading_record("t/cfg/20261213-120000", results_dir=tmp_path)
    rec = json.loads(out.read_text())
    assert out == run / "grading.json"
    assert rec["patches"] == list(grade.PATCH_IDS) and rec["grader"] == "tabco.grade"
    assert len(grade.PATCH_IDS) == 3 and "tabco-matcher-no-anthropic-temperature-v1" in grade.PATCH_IDS
    assert rec["scores_file"] == "scores.json" and rec["scores_sha256"] == grade.file_sha256(run / "scores.json")
    assert rec["graded_at"].endswith("+00:00")


# ── R3-CD-07: the grading record is written after grading and only for a real run ──────────

TASK = "tax/liquidar-iva-bimestral-con-prorrateo/escenario-01"


@pytest.fixture
def lab_root(tmp_path, monkeypatch):
    import anthropic
    import openai

    class NoNet:
        def __init__(self, *a, **k):
            raise RuntimeError("network disabled in tests")

    monkeypatch.setattr(anthropic, "Anthropic", NoNet)
    monkeypatch.setattr(openai, "OpenAI", NoNet)
    monkeypatch.setenv("LAB_ROOT", str(tmp_path))
    return tmp_path


def test_a_mistyped_run_id_fails_and_creates_nothing(lab_root):
    # Before: the wrapper created the run directory, lab-core graded an empty output/ as 0/25.
    from tabco import grade
    typo = f"{TASK}/claude-sonnet-4-6/20261299-000000"
    with pytest.raises(SystemExit, match="run directory not found"):
        grade.main(["--run-id", typo, "--task", TASK, "--judges", "claude-sonnet-4-6"])
    assert not (lab_root / "results").exists()
    run = lab_root / "results" / TASK / "m" / "ts"
    run.mkdir(parents=True)                     # a folder without the agent's output/
    with pytest.raises(SystemExit, match="no output/ folder"):
        grade.main(["--run-id", f"{TASK}/m/ts", "--task", TASK])
    assert sorted(p.name for p in run.iterdir()) == []


def test_record_is_written_after_run_eval_and_hashes_its_scores(lab_root, monkeypatch):
    import json
    import sys
    from lab_core.evaluation import run_eval
    from tabco import grade
    run = lab_root / "results" / TASK / "m" / "ts"
    (run / "output").mkdir(parents=True)
    seen = {}

    def fake_run_eval():
        seen["argv"] = sys.argv[1:]
        seen["record_during_grading"] = (run / "grading.json").exists()
        (run / "scores.json").write_text('{"all_pass": false, "n_criteria": 25}')

    monkeypatch.setattr(run_eval, "main", fake_run_eval)
    argv = ["--run-id", f"{TASK}/m/ts", "--task", TASK, "--judges", "claude-sonnet-4-6"]
    grade.main(argv)
    rec = json.loads((run / "grading.json").read_text())
    assert seen == {"argv": argv, "record_during_grading": False}
    assert rec["scores_sha256"] == grade.file_sha256(run / "scores.json") and rec["graded_at"]


def test_failed_grading_writes_no_record(lab_root, monkeypatch):
    from lab_core.evaluation import run_eval
    from tabco import grade
    run = lab_root / "results" / TASK / "m" / "ts"
    (run / "output").mkdir(parents=True)

    def broken():
        raise RuntimeError("Criteria could not be graded")

    monkeypatch.setattr(run_eval, "main", broken)
    with pytest.raises(RuntimeError):
        grade.main(["--run-id", f"{TASK}/m/ts", "--task", TASK])
    assert not (run / "grading.json").exists()


@pytest.mark.parametrize("argv", [["--run", "a/b/c", "--task", "t"], ["--run-i", "a/b/c", "--task", "t"],
                                  ["--task", "t"]])
def test_run_id_must_be_spelled_out(argv, capsys):
    # argparse's default would read "--run" as "--run-id" in lab-core, but the old wrapper
    # missed it and wrote no record.
    from tabco import grade
    with pytest.raises(SystemExit) as e:
        grade.main(argv)
    assert e.value.code == 2


def test_run_id_is_read_from_the_command_line():
    from tabco import grade
    for argv in (["--task", "x", "--run-id", "a/b/c"], ["--run-id=a/b/c", "--task=x"]):
        assert grade._parser().parse_args(argv).run_id == "a/b/c"
