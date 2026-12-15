"""Runs that did not finish cleanly must be reported, never dropped silently.

Each fixture mirrors what lab-core 1.4.0 leaves on disk:
- harness writes config.json at start and metrics.json at the end;
- run_eval writes scores.json (with n_grading_errors) for a single judge;
- dual grading renames each judge's scores.json to scores_<judge>.json and
  refuses to write scores_dual.json if any criterion could not be graded.
"""

import json
import pytest
import subprocess
import sys

from conftest import VAT_TASK, make_run
from tabco import failures, stats
from tabco.results import load_results, scan_results

TASK = VAT_TASK


def _dir(root, cfg, ts, files):
    d = root / TASK / cfg / ts
    (d / "output").mkdir(parents=True)
    for name, body in files.items():
        (d / name).write_text(json.dumps(body))
    return d


def _fixture(tmp_path):
    res = tmp_path / "results"
    make_run(res, TASK, "cfg", "ok-1", {"j1": {"C-001": "pass"}, "j2": {"C-001": "pass"}},
             metrics={"input_tokens": 1, "output_tokens": 1})
    _dir(res, "cfg", "crashed", {"config.json": {"run_id": "x"}})
    _dir(res, "cfg", "not-graded", {"config.json": {}, "metrics.json": {}})
    _dir(res, "cfg", "dual-aborted", {"config.json": {}, "metrics.json": {},
                                      "scores_j1.json": {"n_grading_errors": 1}})
    _dir(res, "cfg", "judge-error", {"config.json": {}, "metrics.json": {},
                                     "scores.json": {"all_pass": False, "n_criteria": 1, "n_passed": 0,
                                                     "n_grading_errors": 1, "criteria_results": []}})
    # agent-written files inside output/ must never be mistaken for runs
    (res / TASK / "cfg" / "ok-1" / "output" / "config.json").write_text("{}")
    return res


def test_every_incomplete_shape_is_classified(tmp_path):
    runs, inc = scan_results(_fixture(tmp_path))
    assert [r.timestamp for r in runs] == ["ok-1"]
    assert {i.timestamp: i.reason for i in inc} == {
        "crashed": "agent_incomplete",
        "not-graded": "ungraded",
        "dual-aborted": "grading_incomplete",
        "judge-error": "grading_errors",
    }
    assert len(load_results(_fixture(tmp_path / "b"))) == 1


def test_summary_and_failure_report_show_exclusions(tmp_path):
    res = _fixture(tmp_path)
    runs, inc = scan_results(res)
    s = stats.summarize(runs, incomplete=inc)
    assert s["runs_excluded"] == {"agent_incomplete": 1, "grading_errors": 1,
                                  "grading_incomplete": 1, "ungraded": 1}
    md = failures.to_markdown(failures.analyse(res, None), None)
    assert "4 run(s) excluded" in md


def test_stats_cli_warns_on_stderr(tmp_path):
    res = _fixture(tmp_path)
    p = subprocess.run([sys.executable, "-m", "tabco.stats", "summary", str(res), "--json"],
                       capture_output=True, text=True, check=True)
    assert "4 run(s) excluded" in p.stderr
    assert json.loads(p.stdout)["cfg"]["runs_excluded"]["agent_incomplete"] == 1


# ── adversarial-review regressions (results layout) ────────────────

def _cfg_run(root, rel, task, model="claude-x", effort=None, metrics=True, scores=None):
    d = root / rel
    (d / "output").mkdir(parents=True)
    (d / "workspace").mkdir()
    (d / "config.json").write_text(json.dumps({"task": task, "model": model, "reasoning_effort": effort,
                                               "run_id": rel}))
    if metrics:
        (d / "metrics.json").write_text("{}")
    for name, body in (scores or {}).items():
        (d / name).write_text(body if isinstance(body, str) else json.dumps(body))
    return d


_OK = {"scores.json": {"all_pass": True, "n_criteria": 1, "n_passed": 1, "n_grading_errors": 0,
                       "judge_model": "j", "criteria_results": [{"id": "C-001", "verdict": "pass"}]}}


def test_stray_summary_files_do_not_hide_runs(tmp_path):
    res = tmp_path / "results"
    make_run(res, TASK, "cfg", "ts", {"j1": {"C-001": "pass"}})
    (res / "scores_summary.json").write_text("{}")
    (res / TASK.split("/")[0] / "config.json").write_text("{}")
    (res / TASK.split("/")[0] / "scores_by_model.json").write_text("{}")
    runs, inc = scan_results(res)
    assert len(runs) == 1 and inc == []


def test_custom_run_ids_keep_their_identity(tmp_path):
    res = tmp_path / "results"
    _cfg_run(res, "pilot-01", TASK, model="anthropic/claude-x.1", effort="high", scores=_OK)
    _cfg_run(res, f"{TASK}/sonnet/20270101-000000/rep1", TASK, scores=_OK)
    _cfg_run(res, f"{TASK}/mi-agente-v3/20270101-000000", TASK, scores=_OK)
    runs, inc = scan_results(res)
    got = sorted((r.task, r.config, r.timestamp) for r in runs)
    assert inc == []
    assert got == sorted([
        (TASK, "claude-x-1-high", "pilot-01"),
        (TASK, "sonnet/20270101-000000", "rep1"),
        (TASK, "mi-agente-v3", "20270101-000000"),
    ])


def test_crashed_agent_that_was_graded_is_not_a_completed_run(tmp_path):
    res = tmp_path / "results"
    _cfg_run(res, f"{TASK}/m/ts", TASK, metrics=False, scores=_OK)
    runs, inc = scan_results(res)
    assert runs == [] and [i.reason for i in inc] == ["agent_incomplete"]


def test_crash_before_config_json_is_reported(tmp_path):
    res = tmp_path / "results"
    d = res / TASK / "m" / "ts"
    (d / "output").mkdir(parents=True); (d / "workspace").mkdir()
    assert [i.reason for i in scan_results(res)[1]] == ["agent_incomplete"]


def test_truncated_json_is_reported_not_fatal(tmp_path):
    res = tmp_path / "results"
    _cfg_run(res, f"{TASK}/m/a", TASK, scores={"scores.json": '{"all_pass": tr'})
    d = _cfg_run(res, f"{TASK}/m/b", TASK, scores=_OK)
    (d / "metrics.json").write_text('{"input_tok')
    (_cfg_run(res, f"{TASK}/m/c", TASK, scores=_OK) / "config.json").write_text("{")
    runs, inc = scan_results(res)
    assert runs == [] and sorted(i.reason for i in inc) == ["corrupt_json"] * 3


def test_newer_single_judge_regrade_wins_over_old_dual(tmp_path):
    res = tmp_path / "results"
    regrade = dict(_OK["scores.json"], n_grading_errors=2)
    dual = {"per_judge": {"j1": _OK["scores.json"], "j2": _OK["scores.json"]}, "dual_all_pass_rate": 1.0}
    _cfg_run(res, f"{TASK}/m/ts", TASK, scores={"scores_dual.json": dual, "scores.json": regrade})
    runs, inc = scan_results(res)
    assert runs == [] and [i.reason for i in inc] == ["grading_errors"]


def test_symlinked_run_folders_are_followed(tmp_path):
    res, elsewhere = tmp_path / "results", tmp_path / "otro-disco"
    _cfg_run(elsewhere, f"{TASK}/m/ts", TASK, scores=_OK)
    (res / "area-enlazada").parent.mkdir(parents=True, exist_ok=True)
    (res / "enlace").symlink_to(elsewhere, target_is_directory=True)
    runs, _ = scan_results(res)
    assert [r.task for r in runs] == [TASK]


def test_private_underscore_folders_are_not_scanned(tmp_path):
    res = tmp_path / "results"
    _cfg_run(res, f"_blind_keys/x/{TASK}/m/ts", TASK, scores=_OK)
    assert scan_results(res) == ([], [])


# ── adversarial review, round 2 ────────────────────────────────────

@pytest.mark.parametrize("body", ["{}", '{"per_judge": {}, "dual_all_pass_rate": 1}',
                                  '{"per_judge": {"j": {"criteria_results": [{"verdict": "pass"}]}}, "dual_all_pass_rate": 1}',
                                  "[]", '"x"'])
def test_valid_json_of_the_wrong_shape_is_reported_not_fatal(tmp_path, body):
    res = tmp_path / "results"
    _cfg_run(res, f"{TASK}/m/ts", TASK, scores={"scores_dual.json": body})
    runs, inc = scan_results(res)
    assert runs == [] and [i.reason for i in inc] == ["corrupt_json"]


def test_experiments_with_the_same_model_stay_apart(tmp_path):
    res = tmp_path / "results"
    a = _cfg_run(res, f"{TASK}/claude-x/ts1", TASK, scores=_OK)
    b = _cfg_run(res, f"{TASK}/claude-x/ts2", TASK, scores=_OK)
    for d, skills in ((a, ["docx", "xlsx"]), (b, [])):
        cfg = json.loads((d / "config.json").read_text()); cfg["skills"] = skills
        (d / "config.json").write_text(json.dumps(cfg))
    _cfg_run(res, "exp-a/ts", TASK, scores=_OK)
    _cfg_run(res, "exp-b/ts", TASK, scores=_OK)
    labels = sorted(r.config for r in scan_results(res)[0])
    assert labels == ["claude-x [skills: docx,xlsx]", "claude-x [skills: none]", "exp-a", "exp-b"]


def test_archived_run_without_output_or_config_is_read(tmp_path):
    res = tmp_path / "results"
    d = res / TASK / "m" / "ts"; d.mkdir(parents=True)
    (d / "metrics.json").write_text('{"input_tokens": 1}')
    (d / "scores.json").write_text(json.dumps(_OK["scores.json"]))
    runs, inc = scan_results(res)
    assert [r.timestamp for r in runs] == ["ts"] and inc == []


def test_only_the_blind_keys_folder_is_private(tmp_path):
    res = tmp_path / "results"
    _cfg_run(res, f"_archivo/{TASK}/m/ts", TASK, scores=_OK)
    assert len(scan_results(res)[0]) == 1


# ── adversarial review, round 3 ────────────────────────────────────

def test_one_run_with_unknown_skills_does_not_rename_the_config(tmp_path):
    res = tmp_path / "results"
    a = _cfg_run(res, f"{TASK}/opus/ts1", TASK, scores=_OK)
    cfg = json.loads((a / "config.json").read_text()); cfg["skills"] = ["docx", "xlsx"]
    (a / "config.json").write_text(json.dumps(cfg))
    d = res / TASK / "opus" / "ts2"           # crashed before config.json: skills unknown
    (d / "output").mkdir(parents=True); (d / "workspace").mkdir()
    runs, inc = scan_results(res)
    assert [r.config for r in runs] == ["opus"] and [i.config for i in inc] == ["opus"]


def test_stats_cli_fails_on_an_unknown_config(tmp_path):
    res = tmp_path / "results"
    make_run(res, TASK, "opus", "ts", {"j1": {"C-001": "pass"}})
    for args in (["summary", str(res), "--config", "opsu"], ["compare", str(res), "opus", "gpt"]):
        p = subprocess.run([sys.executable, "-m", "tabco.stats", *args], capture_output=True, text=True)
        assert p.returncode == 2 and "no runs" in p.stderr, args
