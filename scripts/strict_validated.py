"""Tasks whose status is 'validated' must have zero warnings, not just zero errors."""

import json
import sys

from tabco.validate import discover_tasks, validate_task

bad = 0
for task_id, d in discover_tasks():
    if json.loads((d / "metadata.co.json").read_text(encoding="utf-8"))["status"] != "validated":
        continue
    rep = validate_task(task_id, d)
    if rep.errors or rep.warnings:
        bad += 1
        print(f"[FAIL] {task_id}")
        for m in rep.errors + rep.warnings:
            print("   ", m)
print("strict check done" if not bad else f"{bad} validated task(s) not clean")
sys.exit(1 if bad else 0)
