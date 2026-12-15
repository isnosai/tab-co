import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TASKS = ROOT / "tasks"
VAT_TASK = "tax/liquidar-iva-bimestral-con-prorrateo/escenario-01"
CLOSE_TASK = "financial-close/conciliar-bancos-y-ajustar-cierre-mensual/escenario-01"


def pytest_configure(config):
    """Warn (never refuse) when these tests would test another checkout's tabco: a copy that kept its
    .venv imports the original's package (R5-V-13). The guard is given this tests/ folder, not the
    current directory, so it warns wherever pytest is run from."""
    from tabco import checkout_guard
    checkout_guard("pytest", writes=False, cwd=ROOT / "tests")


def _copy(tmp_path, task):
    dst = tmp_path / "tasks" / task
    shutil.copytree(TASKS / task, dst)
    return task, dst


@pytest.fixture
def task_copy(tmp_path):
    """A mutable copy of the VAT pilot task under tmp_path/tasks/..."""
    return _copy(tmp_path, VAT_TASK)


@pytest.fixture
def close_task_copy(tmp_path):
    """A mutable copy of the financial-close pilot task (area 'financial-close', not tax work)."""
    return _copy(tmp_path, CLOSE_TASK)


def load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def dump(p: Path, d: dict) -> None:
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def make_run(root: Path, task: str, config: str, ts: str, verdicts_by_judge: dict, metrics: dict | None = None,
             grading: bool = True):
    """Write a fake lab-core run directory. verdicts_by_judge = {judge: {cid: 'pass'|'fail'}}.
    grading=True also writes the grading.json that `python -m tabco.grade` leaves after grading."""
    run = root / task / config / ts
    (run / "output").mkdir(parents=True)
    (run / "workspace").mkdir()
    # what lab-core's harness writes: config.json at start, metrics.json at the end
    (run / "config.json").write_text(json.dumps({"task": task, "model": config, "run_id": f"{task}/{config}/{ts}"}))
    (run / "metrics.json").write_text(json.dumps(metrics or {}))
    per_judge = {}
    for judge, vs in verdicts_by_judge.items():
        n = len(vs)
        k = sum(v == "pass" for v in vs.values())
        per_judge[judge] = {
            "all_pass": k == n, "n_criteria": n, "n_passed": k, "judge_model": judge,
            "criteria_results": [{"id": c, "title": c, "verdict": v, "reasoning": f"{judge} says {v}"} for c, v in vs.items()],
        }
    if len(per_judge) == 1:
        (run / "scores.json").write_text(json.dumps(next(iter(per_judge.values()))))
    else:
        dual = sum(1.0 if s["all_pass"] else 0.0 for s in per_judge.values()) / len(per_judge)
        (run / "scores_dual.json").write_text(json.dumps({"per_judge": per_judge, "dual_all_pass_rate": dual, "all_pass": dual == 1.0}))
    if grading:
        write_record(run)
    return run


def write_record(run: Path, **override) -> Path:
    """The grading.json `python -m tabco.grade` writes for the run's scores file, with the lab-core
    version pyproject.toml pins (the only version tabco.results accepts)."""
    from tabco.grade import grading_record, pinned_lab_core_version, scores_file_in_use
    rec = {**grading_record(scores_file_in_use(run)), "lab_core_version": pinned_lab_core_version(), **override}
    (run / "grading.json").write_text(json.dumps(rec))
    return run / "grading.json"
