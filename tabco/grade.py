"""Grade runs with lab-core's evaluator plus three documented compatibility patches.

    python -m tabco.grade --task <task> --run-id <run-id> [run_eval flags]

Patch 1, judge transport (`tabco-judge-no-anthropic-temperature-v1`). lab-core 1.4.0
sends `temperature` (0.0) to Claude judges it believes accept it, including the
standard LAB judge claude-sonnet-4-6. As of 2026-12-13 the Anthropic API rejects that
field for claude-sonnet-4-6 ("400 temperature: Extra inputs are not permitted"), so
every criterion becomes a grading error and no run can be graded. No lab-core release
fixes it (latest: v1.4.0, checked 2026-12-13). The patch: Claude *judges* send no
`temperature` (the API default applies). Consequence: the Sonnet judge is no longer
sampled at temperature 0, so its verdicts can vary between gradings of the same output.
TAB-CO already treats judge variance as a measured quantity (dual judges, agreement
gates, methodology §6.2).

Patch 2, spreadsheet extraction (`tabco-xlsx-full-precision-v1`). lab-core 1.4.0 shows
the judge each `.xlsx` deliverable as `df.to_string(index=False)`. When a float column
mixes a rate (0,004) with peso amounts, pandas prints the whole column in scientific
notation with 7 significant digits (179.107.351 becomes `1.791074e+08`), so a COP-level
tolerance cannot be checked and a correct workbook can fail. The patch prints floats
with up to 15 significant digits (`179107351`, `0.004`); everything else is unchanged:
same reader (`pd.read_excel(sheet_name=None)`), same sheet headers, same `NaN` for empty
cells, and the other formats (.docx, .pptx, .pdf, text) still go through lab-core.

Patch 3, deliverable matcher transport (`tabco-matcher-no-anthropic-temperature-v1`).
When an agent writes two or more files of a deliverable's extension and none has the
expected name, lab-core asks claude-sonnet-4-6 which file is which
(`scoring._llm_match_deliverables`), again with `temperature` 0.0. The API rejects it,
the matcher's bare `except` swallows the error, the deliverable stays unresolved and
every criterion on it is graded `fail` ("deliverable not found"): a silent false fail.
The patch sends no `temperature` on that call either (same reasoning as patch 1).

Grading record. `main()` refuses a `--run-id` whose run directory or `output/` folder does
not exist (plain `run_eval` raises on a missing run directory; the wrapper never creates one,
so a typo cannot become an all-fail run). After `run_eval` returns it writes
`results/<run-id>/grading.json`: the patch ids, the lab-core version, a UTC timestamp, and
the name and sha256 of the scores file that grading produced (`scores.json` for one judge,
`scores_dual.json` for two). `tabco.results` accepts a record only if it was written by this
wrapper with the current patch set and its hash still matches the scores file, so a run
graded, or later re-graded, by plain `lab_core.evaluation.run_eval` can be told apart.
Options are parsed exactly (no abbreviations such as `--run` for `--run-id`), with the same
options as lab-core 1.4.0's `run_eval`. `main()` also refuses a `--task` other than the run's
own (its `config.json` task, or the task its path names when there is no config.json), so a
run is never graded against another task's rubric, and refuses to grade when the installed
lab-core is not the version `pyproject.toml` pins (`pinned_lab_core_version()`, the one place
the pin is read; `tabco.results` accepts only records that name it). `--task` is normalised
(`normalize_task`: a trailing "/" and a leading "tasks/" are dropped, as are empty parts) before
it is compared with the run's task, and run_eval gets the normalised name, so the scores file
names the run's task. The record also carries `criteria_sha256`, the sha256 of what the judge is
given about the rubric (`criteria_sha256()`: the task title and every criterion, canonical JSON),
so that runs graded against different versions of a task's criteria are not pooled or compared
(`tabco.results.require_consistent_grading`); a record without it (graded before round 5) is
"unknown" and only warned about.

Nothing else changes: same judge models, prompts, schema, retries and dual-judge
aggregation, and the agent adapters and harness tools are untouched. The CHANGELOG
records every patch. Remove a patch once lab-core ships a fix, and log the removal.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import re
import sys
from pathlib import Path

PATCH_IDS = (
    "tabco-judge-no-anthropic-temperature-v1",
    "tabco-xlsx-full-precision-v1",
    "tabco-matcher-no-anthropic-temperature-v1",
)
PATCH_ID = PATCH_IDS[0]  # kept for scripts written against the single-patch wrapper
GRADING_RECORD = "grading.json"


def _full_precision(x: float) -> str:
    return f"{x:.15g}"


def xlsx_text(path: Path) -> str:
    """The text the judge reads for an .xlsx under patch 2 (also used by tabco-render-check)."""
    import pandas as pd
    sheets = pd.read_excel(path, sheet_name=None)
    parts = []
    for sheet_name, df in sheets.items():
        parts.append(f"=== Sheet: {sheet_name} ===")
        parts.append(df.to_string(index=False, float_format=_full_precision))
    return "\n".join(parts)


def _xlsx_full_precision(original):
    def _extract_text(path, *, track_changes):
        if Path(path).suffix.lower() != ".xlsx":
            return original(path, track_changes=track_changes)
        return xlsx_text(Path(path))
    _extract_text.tabco_patched = True
    return _extract_text


def _no_temperature(model, temperature):
    return {}


def apply_patch() -> None:
    from lab_core.evaluation import judge, scoring
    judge.anthropic_temperature_body = _no_temperature      # patch 1: judges
    if not getattr(scoring._extract_text, "tabco_patched", False):
        scoring._extract_text = _xlsx_full_precision(scoring._extract_text)  # patch 2
    scoring.temperature_body = _no_temperature              # patch 3: deliverable matcher


def lab_core_version() -> str | None:
    """The installed lab-core version (what grading actually ran with)."""
    try:
        from importlib.metadata import version
        return version("lab-core")
    except Exception:
        return None


# "lab-core==1.4.0", or the release wheel URL ".../lab_core-1.4.0-py3-none-any.whl".
_PIN = re.compile(r"^\s*lab[-_.]core\b.*?(?:==\s*([0-9][\w.+!-]*)|/lab_core-([0-9][\w.+!]*)-[^/]*\.whl)", re.I)


def _pin_in(requirements: list[str]) -> str | None:
    for req in requirements:
        m = _PIN.match(req)
        if m:
            return m.group(1) or m.group(2)
    return None


def pinned_lab_core_version() -> str | None:
    """The lab-core version TAB-CO pins: extra `run` of pyproject.toml (the installed tabco's
    metadata when the package runs without its checkout). The only place the pin is read: grading
    refuses another installed version and tabco.results refuses records that name another one."""
    import tomllib
    from . import REPO_ROOT
    try:
        data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        return _pin_in(data["project"]["optional-dependencies"]["run"])
    except (OSError, KeyError, TypeError, tomllib.TOMLDecodeError):
        pass
    try:
        from importlib.metadata import requires
        return _pin_in([r for r in requires("tabco") or [] if "extra == \"run\"" in r.replace("'", '"')])
    except Exception:  # noqa: BLE001
        return None


SCORES_FILES = ("scores.json", "scores_dual.json")  # lab-core's precedence (evaluation/report.py)


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def scores_file_in_use(run_dir: Path) -> Path | None:
    """The scores file tabco.results and lab-core's report read: scores.json first, then
    scores_dual.json (dual grading renames each judge's scores.json away)."""
    for name in SCORES_FILES:
        if (Path(run_dir) / name).is_file():
            return Path(run_dir) / name
    return None


def normalize_task(name: str) -> str:
    """A task name as lab-core resolves it, written one way: "tasks/x/y/escenario-01/" and
    "x//y/escenario-01" are "x/y/escenario-01" (lab-core's `paths.task_dir` ignores empty parts;
    the leading "tasks/" is the folder lab-core adds itself)."""
    parts = [p for p in str(name).strip().replace("\\", "/").split("/") if p and p != "."]
    if len(parts) > 2 and parts[0] == "tasks":
        parts = parts[1:]
    return "/".join(parts)


def criteria_sha256(task: dict) -> str:
    """sha256 of what lab-core's judge is given about a task's rubric: the task title (the judge
    prompt's task_description) and every criterion with all its fields (id, title, match_criteria,
    deliverables), sorted by id, as canonical JSON (sorted keys, no spaces, UTF-8). The instructions
    are not part of it: the judge never sees them."""
    criteria = sorted(task.get("criteria") or [], key=lambda c: str(c.get("id")) if isinstance(c, dict) else "")
    blob = json.dumps({"title": task.get("title"), "criteria": criteria},
                      ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def task_criteria_sha256(task: str) -> str | None:
    """criteria_sha256() of the task.json lab-core grades `task` with; None when it cannot be read."""
    try:
        from lab_core import paths
        return criteria_sha256(json.loads((paths.task_dir(task) / "task.json").read_text(encoding="utf-8")))
    except Exception:  # noqa: BLE001  (no task.json, not JSON, lab-core missing: run_eval reports it)
        return None


def grading_record(scores_path: Path | None = None, criteria_hash: str | None = None) -> dict:
    rec = {"grader": "tabco.grade", "patches": list(PATCH_IDS), "lab_core_version": lab_core_version(),
           "graded_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")}
    if scores_path is not None:
        rec["scores_file"] = Path(scores_path).name
        rec["scores_sha256"] = file_sha256(scores_path)
    if criteria_hash is not None:
        rec["criteria_sha256"] = criteria_hash
    return rec


def write_grading_record(run_id: str, results_dir: Path | None = None, criteria_hash: str | None = None) -> Path:
    """Write results/<run-id>/grading.json for the scores file grading just produced, with the
    criteria hash of the rubric it was graded against (when known).
    Raises FileNotFoundError when the run has no scores file (nothing was graded)."""
    if results_dir is None:
        from lab_core import paths
        results_dir = paths.results_dir()
    run_dir = Path(results_dir) / run_id
    scores = scores_file_in_use(run_dir)
    if scores is None:
        raise FileNotFoundError(f"no {' or '.join(SCORES_FILES)} in {run_dir}")
    out = run_dir / GRADING_RECORD
    out.write_text(json.dumps(grading_record(scores, criteria_hash), indent=2) + "\n", encoding="utf-8")
    return out


def _run_task(run_dir: Path, results_dir: Path) -> str | None:
    """The task a run belongs to, read the way tabco.results reads it: config.json's task, else
    the task the default layout's path names; None when neither tells."""
    from .results import _Corrupt, _identity, _read_json
    cfg = None
    if (run_dir / "config.json").is_file():
        try:
            cfg = _read_json(run_dir / "config.json")
        except _Corrupt:
            cfg = None
    ident = _identity(run_dir, results_dir, cfg)
    return ident[0] if ident else None


def _parser() -> argparse.ArgumentParser:
    """lab-core 1.4.0 run_eval's options, parsed without abbreviations (`--run` is an error,
    not `--run-id`), so the run that is graded is always the run that gets the record."""
    p = argparse.ArgumentParser(prog="python -m tabco.grade", allow_abbrev=False,
                                description="lab-core run_eval with TAB-CO's grading patches (tabco/grade.py)")
    p.add_argument("--run-id", required=True)
    p.add_argument("--task", required=True)
    judges = p.add_mutually_exclusive_group()
    judges.add_argument("--judges", nargs="+", metavar="MODEL")
    judges.add_argument("--judge-model")
    judges.add_argument("--dual", action="store_true")
    p.add_argument("--parallel", type=int, default=6)
    p.add_argument("--verbose", action="store_true")
    return p


def _with_task(argv: list[str], task: str) -> list[str]:
    """argv with the value of --task replaced (`--task X` or `--task=X`)."""
    out, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--task" and i + 1 < len(argv):
            out += [a, task]
            i += 2
            continue
        out.append(f"--task={task}" if a.startswith("--task=") else a)
        i += 1
    return out


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    args = _parser().parse_args(argv)
    task = normalize_task(args.task)
    argv = _with_task(argv, task)
    try:
        from lab_core import paths
        results_dir = paths.results_dir()
    except Exception as exc:  # noqa: BLE001  (no LAB root, lab-core missing)
        raise SystemExit(f"[tabco.grade] ERROR: {exc}") from exc
    run_dir = results_dir / args.run_id
    if not (run_dir / "output").is_dir():
        what = "run directory not found" if not run_dir.exists() else "run directory has no output/ folder"
        raise SystemExit(f"[tabco.grade] ERROR: {what}: {run_dir} (check --run-id; nothing was graded)")
    run_task = _run_task(run_dir, results_dir)
    if run_task is None:
        raise SystemExit(f"[tabco.grade] ERROR: cannot tell which task {run_dir} is a run of (no config.json "
                         "with a task, and its path is not <task>/<config>/<timestamp>); nothing was graded")
    if normalize_task(run_task) != task:
        raise SystemExit(f"[tabco.grade] ERROR: --task {args.task} is not the task of run {args.run_id} "
                         f"({run_task}); grading it would apply another task's rubric. Nothing was graded")
    installed, pinned = lab_core_version(), pinned_lab_core_version()
    if installed != pinned:
        raise SystemExit(f"[tabco.grade] ERROR: lab-core {installed or '(not installed)'} is installed but "
                         f"pyproject.toml pins {pinned or '(no pin found)'}; run `uv sync --extra run` "
                         "(a lab-core bump is score-impacting: CHANGELOG). Nothing was graded")
    criteria_hash = task_criteria_sha256(task)
    if criteria_hash is None:
        print(f"[tabco.grade] WARNING: could not read the task.json of {task}; the grading record will not "
              "carry a criteria hash", file=sys.stderr)
    apply_patch()
    print(f"[tabco.grade] lab-core patches active: {', '.join(PATCH_IDS)}")
    from lab_core.evaluation import run_eval
    saved = sys.argv
    sys.argv = [saved[0] if saved else "tabco.grade", *argv]   # run_eval parses sys.argv itself
    try:
        run_eval.main()
    finally:
        sys.argv = saved
    print(f"[tabco.grade] grading record: {write_grading_record(args.run_id, results_dir, criteria_hash)}")


if __name__ == "__main__":
    main()
