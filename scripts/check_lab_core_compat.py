"""Run lab-core's own task validation over every TAB-CO task.

Requires the `run` extra (lab-core). Exits non-zero if lab-core rejects a task
or cannot resolve it from LAB_ROOT. This is the compatibility contract:
TAB-CO tasks must run unmodified on Harvey's harness and grader.
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("LAB_ROOT", str(ROOT))

from lab_core import paths  # noqa: E402
from lab_core.evaluation.run_eval import validate_task_config  # noqa: E402

bad = 0
for tj in sorted((ROOT / "tasks").rglob("task.json")):
    task_id = tj.parent.relative_to(ROOT / "tasks").as_posix()
    try:
        resolved = paths.task_dir(task_id)
        assert resolved.resolve() == tj.parent.resolve(), f"lab-core resolved {resolved}"
        validate_task_config(json.loads(tj.read_text(encoding="utf-8")), tj)
        print(f"[lab-core ok] {task_id}")
    except Exception as exc:  # noqa: BLE001
        bad += 1
        print(f"[lab-core REJECTED] {task_id}: {exc}")
sys.exit(1 if bad else 0)
