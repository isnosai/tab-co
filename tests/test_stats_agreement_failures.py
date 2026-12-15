import json

import numpy as np
import pytest

from conftest import VAT_TASK, make_run
from tabco import agreement, failures, stats
from tabco.results import load_results


# ── stats ──────────────────────────────────────────────────────────

def test_wilson_reference_values():
    lo, hi = stats.wilson_ci(4, 40)
    assert lo == pytest.approx(0.0396, abs=1e-3) and hi == pytest.approx(0.2304, abs=1e-3)


def test_pass_at_k_and_pass_hat_k():
    assert stats.pass_at_k(5, 0, 3) == 0.0
    assert stats.pass_hat_k(5, 5, 3) == 1.0
    assert stats.pass_hat_k(5, 3, 3) == pytest.approx(1 / 10)
    assert stats.pass_at_k(5, 3, 3) == pytest.approx(1.0)


def test_mcnemar_exact():
    assert stats.mcnemar_exact(0, 0) == 1.0
    assert stats.mcnemar_exact(0, 6) == pytest.approx(2 * 0.5 ** 6)


def test_summary_and_compare_on_fake_results(tmp_path):
    res = tmp_path / "results"
    for i in range(10):
        task = f"area/t{i}/escenario-01"
        make_run(res, task, "agent-a", "ts1", {"j1": {"C-001": "pass", "C-002": "pass" if i < 6 else "fail"}})
        make_run(res, task, "agent-b", "ts1", {"j1": {"C-001": "pass", "C-002": "pass" if i < 2 else "fail"}})
    runs = load_results(res)
    a = stats.summarize([r for r in runs if r.config == "agent-a"])
    assert a["n_tasks"] == 10 and a["all_pass_rate"] == pytest.approx(0.6)
    assert a["criterion_pass_rate_pooled"] == pytest.approx(0.8)
    lo, hi = a["all_pass_ci95"]
    assert (lo, hi) == pytest.approx(stats.wilson_cc_ci(6, 10))
    cmp = stats.compare([r for r in runs if r.config == "agent-a"], [r for r in runs if r.config == "agent-b"])
    assert cmp["diff_a_minus_b"] == pytest.approx(0.4)
    assert cmp["diff_ci95_paired_t"] is None   # 10 tasks: below the 30-task bar
    assert cmp["p_value_sign_flip"] < 0.2
    assert cmp["discordant"] == {"a_pass_b_fail": 4, "a_fail_b_pass": 0}


def test_dual_judge_scores_half(tmp_path):
    res = tmp_path / "results"
    make_run(res, "area/t/escenario-01", "cfg", "ts", {"j1": {"C-001": "pass"}, "j2": {"C-001": "fail"}})
    (run,) = load_results(res)
    assert run.all_pass == 0.5 and run.verdicts["C-001"] == ["pass", "fail"]


# ── agreement ──────────────────────────────────────────────────────

def test_kappa_and_ac1():
    a = np.array([1, 1, 0, 0, 1, 0, 1, 1])
    assert agreement.cohen_kappa(a, a) == pytest.approx(1.0)
    b = np.array([1, 0, 0, 1, 1, 0, 1, 0])
    # po = 5/8; pa = 5/8, pb = 4/8 -> pe = 0.5 -> kappa = 0.25
    assert agreement.cohen_kappa(a, b) == pytest.approx(0.25)
    # prevalence paradox: high agreement, low kappa, AC1 stays high
    x = np.array([1] * 18 + [0, 1]); y = np.array([1] * 18 + [1, 0])
    assert agreement.cohen_kappa(x, y) < 0 < agreement.gwet_ac1(x, y)


def test_report_false_pass_and_rewrite_flags(tmp_path):
    rows = ["item_id,rater,verdict"]
    for i in range(10):
        item = f"t::C-001::run{i}"
        gold = "fail" if i < 5 else "pass"
        rows += [f"{item},contadora-1,{gold}", f"{item},contador-2,{gold}", f"{item},judge:m,pass"]
    p = tmp_path / "v.csv"; p.write_text("\n".join(rows))
    rep = agreement.report(agreement.load_long([p]))
    j = rep["pooled"]["judges"]["judge:m"]
    assert j["false_pass_rate"] == pytest.approx(1.0) and j["false_fail_rate"] == 0
    assert rep["pooled"]["criteria_to_rewrite"][0]["criterion"] == "t::C-001"
    assert rep["blocked_tasks"] == ["t"] and rep["publishable_tasks"] == []


# ── failures (joins real task metadata) ────────────────────────────

def test_failure_report_uses_metadata(tmp_path):
    res = tmp_path / "results"
    cfg = json.loads((agreement.TASKS_DIR / VAT_TASK / "task.json").read_text(encoding="utf-8"))
    verdicts = {c["id"]: "pass" for c in cfg["criteria"]}
    verdicts["C-007"] = "fail"   # plazo: late August invoice (art. 496)
    verdicts["C-012"] = "fail"   # calculo: total IVA descontable
    make_run(res, VAT_TASK, "agent", "ts", {"j1": verdicts, "j2": verdicts},
             metrics={"documents_read": 8, "total_documents": 9})
    a = failures.analyse(res, None)
    assert a["fail_rate_by_category"]["plazo"][0] > 0
    assert a["fail_rate_by_category"]["calculo"][0] > 0
    assert a["fail_rate_by_category"]["norma"][0] == 0
    md = failures.to_markdown(a, "agent")
    assert "Deadline skill" in md and "C-007" in md


# ── intervals: degenerate, small-n, weighted, paired ───────────────

def test_all_fail_never_reports_a_zero_width_interval(tmp_path):
    res = tmp_path / "results"
    for i in range(12):
        make_run(res, f"area/t{i}/escenario-01", "cfg", "ts", {"j1": {"C-001": "fail", "C-002": "pass"}})
    s = stats.summarize(load_results(res))
    lo, hi = s["all_pass_ci95"]
    assert s["all_pass_rate"] == 0 and lo == 0 and hi > 0.2
    lo, hi = s["criterion_pass_rate_pooled_ci95"]
    assert lo < 0.5 < hi and "warning" not in s


def test_two_tasks_warn_and_admit_ignorance(tmp_path):
    res = tmp_path / "results"
    for i, v in enumerate(["pass", "fail"]):
        for ts in ("r1", "r2", "r3"):
            make_run(res, f"area/t{i}/escenario-01", "cfg", ts, {"j1": {"C-001": v}})
    s = stats.summarize(load_results(res))
    assert "2 task(s)" in s["warning"]
    lo, hi = s["all_pass_ci95"]
    assert lo < 0.1 and hi > 0.9
    assert s["pass^3"] == pytest.approx(0.5)


def test_pooled_interval_uses_effective_number_of_tasks():
    # One task with 200 criteria and eight with 1: n_eff ~ 1.08, not 9.
    w = np.array([200.0] + [1.0] * 8)
    r = np.array([0.5] + [1.0] * 8)
    lo, hi = stats.rate_ci(r, weights=w)
    n_eff = w.sum() ** 2 / (w ** 2).sum()
    assert n_eff < 1.1
    assert (lo, hi) == pytest.approx(stats.wilson_cc_ci(float((r * w).sum() / w.sum()) * n_eff, n_eff))
    assert hi - lo > stats.rate_ci(r)[1] - stats.rate_ci(r)[0]


@pytest.mark.parametrize("df,expected", [(5, 2.5706), (9, 2.2622), (19, 2.0930), (39, 2.0227), (200, 1.9719)])
def test_t_quantile_matches_tables(df, expected):
    assert stats.t_quantile(0.975, df) == pytest.approx(expected, abs=2e-3)


def test_compare_reports_t_interval_from_30_tasks(tmp_path):
    res = tmp_path / "results"
    for i in range(34):
        make_run(res, f"area/t{i}/escenario-01", "a", "ts", {"j1": {"C-001": "pass" if i < 16 else "fail"}})
        make_run(res, f"area/t{i}/escenario-01", "b", "ts", {"j1": {"C-001": "pass" if i < 6 else "fail"}})
    runs = load_results(res)
    c = stats.compare([r for r in runs if r.config == "a"], [r for r in runs if r.config == "b"])
    lo, hi = c["diff_ci95_paired_t"]
    assert lo < 10 / 34 < hi and lo > 0
    assert c["mcnemar_exact_p"] == pytest.approx(2 * 0.5 ** 10)


@pytest.mark.parametrize("k,n", [(0, 10), (1, 10), (5, 10), (10, 10), (2.5, 12), (0, 40), (39, 40)])
def test_continuity_corrected_wilson_contains_plain_wilson(k, n):
    lo, hi = stats.wilson_cc_ci(k, n)
    plo, phi = stats.wilson_ci(k, n)
    assert lo <= plo + 1e-12 and hi >= phi - 1e-12 and 0 <= lo <= hi <= 1
    if k == 0:
        assert lo == 0 and hi > 0.2 if n == 10 else hi > 0.05


def test_compare_withholds_interval_when_it_cannot_be_honest(tmp_path):
    res = tmp_path / "results"
    for i in range(12):   # fewer than 20 tasks
        make_run(res, f"area/t{i}/escenario-01", "a", "ts", {"j1": {"C-001": "pass" if i % 2 else "fail"}})
        make_run(res, f"area/t{i}/escenario-01", "b", "ts", {"j1": {"C-001": "fail"}})
    runs = load_results(res)
    c = stats.compare([r for r in runs if r.config == "a"], [r for r in runs if r.config == "b"])
    assert c["diff_ci95_paired_t"] is None and "only the p-values" in c["warning"]
    res2 = tmp_path / "results2"
    for i in range(25):  # enough tasks, identical outcomes
        for cfg in ("a", "b"):
            make_run(res2, f"area/t{i}/escenario-01", cfg, "ts", {"j1": {"C-001": "fail"}})
    runs = load_results(res2)
    c = stats.compare([r for r in runs if r.config == "a"], [r for r in runs if r.config == "b"])
    assert c["diff_ci95_paired_t"] is None and "no variation" in c["warning"]


@pytest.mark.parametrize("k,n", [(0.05, 10), (0.01, 40), (0.07, 5), (9.95, 10), (39.99, 40)])
def test_corrected_wilson_always_contains_the_estimate(k, n):
    lo, hi = stats.wilson_cc_ci(k, n)
    assert lo <= k / n <= hi


def test_levers_cover_exactly_the_schema_categories():
    schema = json.loads((agreement.TASKS_DIR.parent / "schemas" / "metadata.co.schema.json").read_text(encoding="utf-8"))
    enum = schema["properties"]["criteria_meta"]["patternProperties"]["^C-[0-9]{3}$"]["properties"]["category"]["enum"]
    assert set(failures.LEVERS) == set(enum)


def test_report_breaks_judge_errors_down_by_category(tmp_path):
    task = "area/tarea/escenario-01"
    (tmp_path / task).mkdir(parents=True)
    (tmp_path / task / "metadata.co.json").write_text(json.dumps(
        {"criteria_meta": {"C-001": {"category": "calculo"}, "C-002": {"category": "asiento"},
                           "C-003": {"category": "norma"}}}), encoding="utf-8")
    rows = ["item_id,rater,verdict"]
    for i in range(4):
        for cid, gold, judge in (("C-001", "fail", "pass"), ("C-002", "pass", "fail"), ("C-003", "fail", "fail")):
            item = f"{task}::{cid}::run{i}"
            rows += [f"{item},contadora-1,{gold}", f"{item},contador-2,{gold}", f"{item},judge:m,{judge}"]
    p = tmp_path / "v.csv"; p.write_text("\n".join(rows))
    by_cat = agreement.report(agreement.load_long([p]), tasks_dir=tmp_path)["pooled"]["judges_by_category"]["judge:m"]
    assert by_cat["calculo"]["false_pass_rate"] == 1.0 and by_cat["calculo"]["false_fail_rate"] is None
    assert by_cat["asiento"]["false_fail_rate"] == 1.0 and by_cat["asiento"]["false_pass_rate"] is None
    assert by_cat["norma"]["false_pass_rate"] == 0.0 and by_cat["norma"]["n"] == 4


# ── round 2 benchmark red team (R2-BR-16) and code red team (R2-CD-16) ──────

def test_dual_judge_split_is_a_failed_run_for_pass_k_not_a_dropped_task(tmp_path):
    res = tmp_path / "results"
    # task a: three runs, one with the judges split (0,5); task b: three clean passes
    make_run(res, "area/a/escenario-01", "cfg", "r1", {"j1": {"C-001": "pass"}, "j2": {"C-001": "fail"}})
    for ts in ("r2", "r3"):
        make_run(res, "area/a/escenario-01", "cfg", ts, {"j1": {"C-001": "pass"}, "j2": {"C-001": "pass"}})
    for ts in ("r1", "r2", "r3"):
        make_run(res, "area/b/escenario-01", "cfg", ts, {"j1": {"C-001": "pass"}, "j2": {"C-001": "pass"}})
    runs = load_results(res)
    split = [r for r in runs if r.task == "area/a/escenario-01" and r.timestamp == "r1"][0]
    assert split.all_pass == 0.5 and split.strict_pass == 0.0
    s = stats.summarize(runs)
    assert s["tasks_with_3+_runs"] == 2                       # task a is not dropped
    assert s["pass^3"] == pytest.approx(0.5)                  # a: 2 of 3 strict passes -> 0; b -> 1
    assert s["pass@3"] == pytest.approx(1.0)
    assert "every judge" in s["pass_k_basis"]


def test_runs_without_a_tabco_grading_record_are_counted(tmp_path):
    from tabco.results import describe_ungraded_by_tabco
    res = tmp_path / "results"
    make_run(res, "area/a/escenario-01", "cfg", "r1", {"j1": {"C-001": "pass"}})
    make_run(res, "area/a/escenario-01", "cfg", "r2", {"j1": {"C-001": "pass"}}, grading=False)
    runs = load_results(res)
    assert {r.timestamp: r.grading is None for r in runs} == {"r1": False, "r2": True}
    assert stats.summarize(runs)["runs_without_tabco_grading_record"] == 1
    w = describe_ungraded_by_tabco(runs)
    assert "1 run(s) have no valid grading.json" in w and "cfg: 1 no grading.json" in w


# ── round 3 code red team (R3-CD-07, -08, -14, -17) ─────────────────────────────

def _one(res):
    (run,) = load_results(res)
    return run


def test_stale_record_after_a_plain_lab_core_regrade_counts_as_missing(tmp_path):
    res = tmp_path / "results"
    d = make_run(res, "area/a/escenario-01", "cfg", "r1", {"j1": {"C-001": "fail"}})
    assert _one(res).grading is not None
    # plain run_eval re-grades: scores.json changes, grading.json stays
    (d / "scores.json").write_text(json.dumps({"all_pass": True, "n_criteria": 1, "n_passed": 1, "judge_model": "j1",
                                               "criteria_results": [{"id": "C-001", "verdict": "pass"}]}))
    run = _one(res)
    assert run.grading is None and run.grading_issue == "stale"
    from tabco.results import describe_ungraded_by_tabco
    assert "does not match the scores file" in describe_ungraded_by_tabco([run])


@pytest.mark.parametrize("override,issue", [
    ({"grader": None}, "not_tabco"),
    ({"patches": ["p"]}, "other_patches"),
    ({"patches": ["tabco-judge-no-anthropic-temperature-v1"]}, "other_patches"),
    ({"lab_core_version": None}, "no_lab_core_version"),
    ({"scores_sha256": None}, "stale"),
    ({"scores_file": "scores_dual.json"}, "stale"),
])
def test_incomplete_or_foreign_records_are_not_accepted(tmp_path, override, issue):
    from conftest import write_record
    res = tmp_path / "results"
    d = make_run(res, "area/a/escenario-01", "cfg", "r1", {"j1": {"C-001": "pass"}})
    write_record(d, **override)
    run = _one(res)
    assert run.grading is None and run.grading_issue == issue


def test_an_empty_record_is_not_a_tabco_grading(tmp_path):
    res = tmp_path / "results"
    d = make_run(res, "area/a/escenario-01", "cfg", "r1", {"j1": {"C-001": "pass"}})
    (d / "grading.json").write_text("{}")
    assert _one(res).grading is None


def test_dual_judge_record_hashes_scores_dual(tmp_path):
    res = tmp_path / "results"
    make_run(res, "area/a/escenario-01", "cfg", "r1", {"j1": {"C-001": "pass"}, "j2": {"C-001": "pass"}})
    run = _one(res)
    assert run.grading is not None and run.grading["scores_file"] == "scores_dual.json"


def test_different_lab_core_versions_are_warned(tmp_path):
    from conftest import write_record
    from tabco.results import describe_ungraded_by_tabco
    res = tmp_path / "results"
    make_run(res, "area/a/escenario-01", "cfg", "r1", {"j1": {"C-001": "pass"}})
    write_record(make_run(res, "area/a/escenario-01", "cfg", "r2", {"j1": {"C-001": "pass"}}), lab_core_version="1.5.0")
    assert "different lab-core versions (1.4.0, 1.5.0)" in describe_ungraded_by_tabco(load_results(res))


def _stats_cli(*args):
    import subprocess
    import sys
    return subprocess.run([sys.executable, "-m", "tabco.stats", *map(str, args)], capture_output=True, text=True)


def test_stats_refuses_to_pool_recorded_and_unrecorded_runs(tmp_path):
    res = tmp_path / "results"
    make_run(res, "area/a/escenario-01", "cfg", "r1", {"j1": {"C-001": "pass"}})
    make_run(res, "area/a/escenario-01", "cfg", "r2", {"j1": {"C-001": "fail"}}, grading=False)
    for args in (["summary", res], ["summary", res, "--config", "cfg"]):
        p = _stats_cli(*args)
        assert p.returncode == 2 and "refusing to pool" in p.stderr and p.stdout == "", args
    p = _stats_cli("summary", res, "--allow-mixed", "--json")
    assert p.returncode == 0 and "--allow-mixed: pooling" in p.stderr
    assert json.loads(p.stdout)["cfg"]["all_pass_rate"] == 0.5


def test_stats_compare_refuses_a_patched_config_against_an_unpatched_one(tmp_path):
    res = tmp_path / "results"
    make_run(res, "area/a/escenario-01", "a", "r1", {"j1": {"C-001": "pass"}})
    make_run(res, "area/a/escenario-01", "b", "r1", {"j1": {"C-001": "fail"}}, grading=False)
    assert _stats_cli("compare", res, "a", "b").returncode == 2
    assert _stats_cli("compare", res, "a", "b", "--allow-mixed").returncode == 0
    # configurations reported separately are not pooled: no refusal
    assert _stats_cli("summary", res).returncode == 0


def test_runs_all_without_a_record_are_warned_not_refused(tmp_path):
    res = tmp_path / "results"
    make_run(res, "area/a/escenario-01", "cfg", "r1", {"j1": {"C-001": "pass"}}, grading=False)
    p = _stats_cli("summary", res)
    assert p.returncode == 0 and "no valid grading.json" in p.stderr


def test_pooled_criterion_rate_with_a_rubric_that_changed_size(tmp_path):
    # T1 went from 25 to 24 criteria: every criterion passed in both runs, so the rate is 1, not 1.0208.
    res = tmp_path / "results"
    make_run(res, "area/a/escenario-01", "cfg", "r1", {"j1": {f"C-{i:03d}": "pass" for i in range(1, 25)}})
    make_run(res, "area/a/escenario-01", "cfg", "r2", {"j1": {f"C-{i:03d}": "pass" for i in range(1, 26)}})
    s = stats.summarize(load_results(res), k=2)
    assert s["criterion_pass_rate_pooled"] == pytest.approx(1.0)
    assert s["criterion_pass_rate_pooled_ci95"][1] <= 1.0
    assert "24, 25 criteria" in s["rubric_size_warning"]


def test_pooled_rate_is_passes_over_criteria_within_a_task(tmp_path):
    res = tmp_path / "results"
    # task a: 24 criteria, 12 pass; then 26 criteria, 26 pass -> 38/50; task b: 10 of 10
    make_run(res, "area/a/escenario-01", "cfg", "r1", {"j1": {f"C-{i:03d}": "pass" if i <= 12 else "fail" for i in range(1, 25)}})
    make_run(res, "area/a/escenario-01", "cfg", "r2", {"j1": {f"C-{i:03d}": "pass" for i in range(1, 27)}})
    make_run(res, "area/b/escenario-01", "cfg", "r1", {"j1": {f"C-{i:03d}": "pass" for i in range(1, 11)}})
    s = stats.summarize(load_results(res), k=1)
    assert s["criterion_pass_rate_pooled"] == pytest.approx((38 / 50 * 25 + 1.0 * 10) / 35)


def test_pooled_rate_is_unchanged_when_rubrics_have_one_size(tmp_path):
    res = tmp_path / "results"
    for i in range(3):
        make_run(res, f"area/t{i}/escenario-01", "cfg", "r1", {"j1": {"C-001": "pass", "C-002": "pass" if i else "fail"}})
    s = stats.summarize(load_results(res))
    assert s["criterion_pass_rate_pooled"] == pytest.approx(5 / 6) and "rubric_size_warning" not in s


def test_stats_cli_rejects_k_below_one_and_a_missing_directory(tmp_path):
    res = tmp_path / "results"
    make_run(res, "area/a/escenario-01", "cfg", "r1", {"j1": {"C-001": "pass"}})
    for k in ("0", "-1"):
        assert _stats_cli("summary", res, "--k", k).returncode == 2
    with pytest.raises(ValueError):
        stats.summarize(load_results(res), k=0)
    p = _stats_cli("summary", tmp_path / "no-such-dir")
    assert p.returncode == 2 and "not found" in p.stderr


def test_holdout_categories_come_from_extra_tasks_dirs_and_unknown_is_warned(tmp_path, capsys):
    # R2-CD-14: published scores come from holdout tasks outside tasks/
    public, holdout = tmp_path / "tasks", tmp_path / "holdout"
    for root, task, cat in ((public, "area/pub/escenario-01", "calculo"), (holdout, "area/hold/escenario-01", "asiento")):
        (root / task).mkdir(parents=True)
        (root / task / "metadata.co.json").write_text(json.dumps({"criteria_meta": {"C-001": {"category": cat}}}))
    rows = ["item_id,rater,verdict"]
    for task in ("area/pub/escenario-01", "area/hold/escenario-01", "area/lost/escenario-01"):
        for i in range(3):
            item = f"{task}::C-001::run{i}"
            rows += [f"{item},contadora-1,pass", f"{item},contador-2,pass", f"{item},judge:m,pass"]
    p = tmp_path / "v.csv"; p.write_text("\n".join(rows))
    rep = agreement.report(agreement.load_long([p]), tasks_dir=[public, holdout])
    cats = rep["pooled"]["judges_by_category"]["judge:m"]
    assert cats["calculo"]["n"] == 3 and cats["asiento"]["n"] == 3
    assert cats[agreement.UNKNOWN_CATEGORY]["n"] == 3
    assert "area/lost/escenario-01" in rep["warnings"][0]
    assert agreement.main(["report", str(p), "--tasks-dir", str(public), "--tasks-dir", str(holdout)]) == 0
    assert "area/lost/escenario-01" in capsys.readouterr().err


def test_docs_match_the_grading_code():
    # R3-CD-14: (a) grade.py's docstring counts its patches; (b) the CHANGELOG's "must not be pooled"
    # is enforced and says how to override it; (c) the R2-CD-21 limitation is recorded in §10.
    import re
    from tabco import REPO_ROOT, grade
    words = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}
    assert grade.__doc__.splitlines()[0].count(f"plus {words[len(grade.PATCH_IDS)]} documented") == 1
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    record = next(line for line in changelog.splitlines() if line.startswith("- **grading** (record)"))
    assert "must not be pooled" in record and "refuses" in record and "--allow-mixed" in record
    methodology = (REPO_ROOT / "docs/methodology.md").read_text(encoding="utf-8")
    threats = methodology.split("## 10. Threats to validity", 1)[1].split("\n## ", 1)[0]
    assert re.search(r"(?m)^\d+\. \*\*Wide input documents in text-only harnesses\.\*\*", threats)
