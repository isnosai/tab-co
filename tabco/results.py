"""Read lab-core result directories.

Layout written by lab-core v1.4.0 (harness/run.py, evaluation/run_eval.py):

    results/<run-id>/            default run-id: <task>/<model>[-<effort>]/<YYYYmmdd-HHMMSS>
        output/ workspace/       created first
        config.json              written once the sandbox is up: model, task, run_id, …
        transcript.jsonl
        metrics.json             written when the agent loop ends
        scores.json              single judge (dual grading renames it to scores_<judge>.json)
        scores_dual.json         dual judge: {"per_judge": {model: scores}, "dual_all_pass_rate": 0|.5|1}
        grading.json             written by `python -m tabco.grade` after grading: patch ids, lab-core
                                 version, timestamp, the name and sha256 of the scores file, and
                                 (since round 5) criteria_sha256, the hash of the rubric graded with

Identity comes from config.json, not from path depth, so custom --run-id
values (shallower or deeper than the default) are read correctly. The config
label is the path between the task and the run directory when the run sits
under <task>/; otherwise the run-id's leading part ("exp-a/<ts>" -> "exp-a"),
or, for a one-part run-id, the model and effort as lab-core derives its
default run-id. When runs that share a label used different skill sets
(config.json "skills"), the label gets a " [skills: …]" suffix so that
experiments are never pooled by accident.

Runs that did not finish cleanly are never dropped silently (that would bias
every rate toward the runs that happened to complete). scan_results() returns
them as Incomplete records with a reason, and every CLI reports them:

    agent_incomplete     no metrics.json: the harness crashed or was killed, even if
                         someone graded the partial output afterwards
    ungraded             the agent finished but no scores file exists
    grading_incomplete   per-judge scores_<judge>.json exist but lab-core refused to
                         write scores_dual.json because some criteria could not be graded
    grading_errors       the scores file in use has n_grading_errors > 0 (an "error"
                         verdict is a judge failure, not an agent failure)
    corrupt_json         a run file is truncated, not valid JSON, or valid JSON that is not
                         the shape lab-core writes
    task_mismatch        the scores file names another task than the run (graded with a wrong
                         --task, so with another task's rubric)
    unrecognized_layout  looks like a run (output/ next to run files) but its task
                         cannot be determined

Which scores file counts: scores.json first, then scores_dual.json, the same
precedence as lab-core's evaluation/report.py. Dual grading renames
scores.json away, so a scores.json next to scores_dual.json was written by a
later single-judge re-grade.

A run counts as graded by `python -m tabco.grade` (Run.grading is the record) only when
grading.json says grader "tabco.grade", lists exactly the current PATCH_IDS, names the lab-core
version pyproject.toml pins (tabco.grade.pinned_lab_core_version), and its scores-file name and
sha256 match the scores file in use. Otherwise Run.grading is None and Run.grading_issue says why
("missing", "stale", …): a stale record is one left behind by a later re-grade with plain
lab-core, which tabco-stats must not count as patched. Run.lab_core_version is the version the
record names, valid or not.

CLIs that pool runs (tabco-stats, tabco-agreement, tabco-failures) refuse to pool runs with and
without a valid record unless --allow-mixed is passed: require_consistent_grading(). The same rule
refuses to pool runs of one task whose records name different criteria hashes (the rubric changed
between them, R5-V-16) and warns when a run's hash is unknown (no valid record, or a record written
before the hash was recorded). Task names are compared after tabco.grade.normalize_task.
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .grade import GRADING_RECORD, PATCH_IDS, file_sha256, normalize_task, pinned_lab_core_version


@dataclass
class Run:
    task: str
    config: str
    timestamp: str
    path: Path
    all_pass: float              # 0/1 single judge; 0/0.5/1 dual judge (mean of judges)
    criterion_frac: float        # fraction of criteria passed (mean over judges)
    n_criteria: int
    judges: list[str]
    # criterion id -> list of verdicts, one per judge ("pass" | "fail" | "error")
    verdicts: dict[str, list[str]] = field(default_factory=dict)
    reasoning: dict[str, list[str]] = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)
    # 1 only if every judge passed every criterion (single judge: same as all_pass). pass@k and
    # pass^k use this conservative boolean; all_pass keeps lab-core's mean-of-judges score.
    strict_pass: float | None = None
    # contents of grading.json when it is a valid, current record of `python -m tabco.grade`;
    # None otherwise, with the reason in grading_issue
    grading: dict | None = None
    grading_issue: str | None = None
    # lab-core version named by grading.json, whether or not the record is valid (None: no record)
    lab_core_version: str | None = None
    # sha256 of the rubric the run was graded against (tabco.grade.criteria_sha256), from a valid
    # record; None when unknown (no valid record, or a record written before round 5)
    criteria_sha256: str | None = None

    def __post_init__(self):
        if self.strict_pass is None:
            self.strict_pass = 1.0 if self.all_pass == 1.0 else 0.0


@dataclass
class Incomplete:
    task: str
    config: str
    timestamp: str
    path: Path
    reason: str


class _Corrupt(Exception):
    pass


def _read_json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise _Corrupt(p.name) from exc
    if not isinstance(d, dict):
        raise _Corrupt(p.name)
    return d


def _from_single(scores: dict) -> tuple[float, float, int, dict, dict]:
    n = scores.get("n_criteria") or 0
    frac = (scores.get("n_passed", 0) / n) if n else 0.0
    v, why = {}, {}
    for c in scores.get("criteria_results", []):
        v.setdefault(c["id"], []).append(c.get("verdict", "fail"))
        why.setdefault(c["id"], []).append(c.get("reasoning", ""))
    return (1.0 if scores.get("all_pass") else 0.0), frac, n, v, why


def _model_label(cfg: dict) -> str | None:
    """lab-core's default model directory: <model short name>[-<effort>]."""
    model = cfg.get("model")
    if not model:
        return None
    effort = cfg.get("reasoning_effort")
    return model.split("/")[-1].replace(".", "-") + (f"-{effort}" if effort else "")


_NOT_RUN_DIRS = {"output", "workspace"}  # agent-writable folders inside a run
_PRIVATE_DIRS = {"_blind_keys"}          # TAB-CO's own private files under results/
_SCORE_FILES = {"scores.json", "scores_dual.json"}


def _is_lab_core_config(p: Path) -> bool:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(d, dict) and ("run_id" in d or "task" in d)


def _is_lab_core_scores(p: Path) -> bool:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(d, dict) and ("criteria_results" in d or "per_judge" in d)


def _looks_like_run(d: Path, names: set[str], dirs: set[str]) -> bool:
    if "config.json" in names and _is_lab_core_config(d / "config.json"):
        return True
    # An archived run (no config.json, no output/) is still a run if its scores are lab-core's.
    if any(n in names and _is_lab_core_scores(d / n) for n in _SCORE_FILES):
        return True
    has_run_file = bool(names & (_SCORE_FILES | {"metrics.json"})) or any(
        n.startswith("scores_") and n.endswith(".json") for n in names)
    # Without config.json, only a folder that also has the agent's output/ is a run.
    # (Stray summaries such as results/scores_summary.json are not runs.)
    return "output" in dirs and (has_run_file or "workspace" in dirs)


def _run_dirs(root: Path) -> list[Path]:
    found, seen = [], set()
    for cur, dirnames, filenames in os.walk(root, followlinks=True):
        real = os.path.realpath(cur)
        if real in seen:          # symlink cycle or duplicate link
            dirnames[:] = []
            continue
        seen.add(real)
        d = Path(cur)
        rel_parts = d.relative_to(root).parts
        if _NOT_RUN_DIRS & set(rel_parts) or (rel_parts and rel_parts[0] in _PRIVATE_DIRS):
            dirnames[:] = []      # never look inside output/, workspace/ or TAB-CO's private folders
            continue
        if _looks_like_run(d, set(filenames), set(dirnames)):
            found.append(d)
    return sorted(found)


def _identity(d: Path, root: Path, cfg: dict | None) -> tuple[str, str, str] | None:
    rel = d.relative_to(root).as_posix()
    task = (cfg or {}).get("task")
    task = normalize_task(task) if isinstance(task, str) else task
    if task:
        if rel.startswith(task + "/"):
            middle = rel[len(task) + 1:].split("/")
            label = "/".join(middle[:-1]) or _model_label(cfg) or "unknown"
            return task, label, middle[-1]
        parts = rel.split("/")
        return task, "/".join(parts[:-1]) or _model_label(cfg) or "unknown", parts[-1]
    parts = rel.split("/")
    if len(parts) >= 4:            # default layout, no config.json to read
        return "/".join(parts[:-2]), parts[-2], parts[-1]
    return None


GRADING_ISSUES = {
    "missing": "no grading.json (graded by plain lab-core)",
    "not_tabco": "grading.json was not written by tabco.grade",
    "other_patches": "grading.json lists a different patch set from this tabco.grade",
    "no_lab_core_version": "grading.json has no lab-core version",
    "other_lab_core": "grading.json names a lab-core version other than the one pyproject.toml pins "
                      "(a lab-core bump is score-impacting: re-grade)",
    "stale": "grading.json does not match the scores file (re-graded after tabco.grade, "
             "or written by an older tabco.grade)",
}


def check_grading_record(d: Path, scores_path: Path) -> tuple[dict | None, str | None]:
    """(record, None) when grading.json is a valid record of the grading that wrote scores_path;
    (None, issue) otherwise (issue is a key of GRADING_ISSUES)."""
    p = d / GRADING_RECORD
    if not p.exists():
        return None, "missing"
    rec = _read_json(p)
    if rec.get("grader") != "tabco.grade":
        return None, "not_tabco"
    if rec.get("patches") != list(PATCH_IDS):
        return None, "other_patches"
    if not isinstance(rec.get("lab_core_version"), str) or not rec["lab_core_version"]:
        return None, "no_lab_core_version"
    if rec["lab_core_version"] != pinned_lab_core_version():
        return None, "other_lab_core"
    if rec.get("scores_file") != scores_path.name or rec.get("scores_sha256") != file_sha256(scores_path):
        return None, "stale"
    return rec, None


def _record_version(d: Path) -> str | None:
    """The lab-core version grading.json names (valid record or not)."""
    try:
        rec = json.loads((d / GRADING_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    v = rec.get("lab_core_version") if isinstance(rec, dict) else None
    return v if isinstance(v, str) and v else None


def _task_mismatch(scores: dict, task: str) -> bool:
    """lab-core writes the --task it graded with into every scores file (compared normalised:
    "x/y/escenario-01/" is the task "x/y/escenario-01")."""
    named = scores.get("task")
    return isinstance(named, str) and bool(named) and normalize_task(named) != normalize_task(task)


_SHA256 = re.compile(r"[0-9a-f]{64}")


def _criteria_hash(record: dict | None) -> str | None:
    """The criteria hash a valid record names; None when there is no valid record or no hash."""
    h = (record or {}).get("criteria_sha256")
    return h if isinstance(h, str) and _SHA256.fullmatch(h) else None


def _load(d: Path, ident: tuple[str, str, str], metrics: dict) -> Run | Incomplete:
    task, config, ts = ident
    single, dual = d / "scores.json", d / "scores_dual.json"
    if single.exists():
        s = _read_json(single)
        if _task_mismatch(s, task):
            return Incomplete(task, config, ts, d, "task_mismatch")
        if s.get("n_grading_errors"):
            return Incomplete(task, config, ts, d, "grading_errors")
        grading, issue = check_grading_record(d, single)
        ap, frac, n, v, why = _from_single(s)
        return Run(task, config, ts, d, ap, frac, n, [s.get("judge_model", "?")], v, why, metrics,
                   strict_pass=ap, grading=grading, grading_issue=issue, lab_core_version=_record_version(d),
                   criteria_sha256=_criteria_hash(grading))
    if dual.exists():
        agg = _read_json(dual)
        if _task_mismatch(agg, task) or any(_task_mismatch(s, task) for s in agg["per_judge"].values()):
            return Incomplete(task, config, ts, d, "task_mismatch")
        verdicts: dict[str, list[str]] = {}
        reasoning: dict[str, list[str]] = {}
        fracs, n = [], 0
        for _, s in agg["per_judge"].items():
            if s.get("n_grading_errors"):
                return Incomplete(task, config, ts, d, "grading_errors")
            _, frac, n, v, why = _from_single(s)
            fracs.append(frac)
            for k, vs in v.items():
                verdicts.setdefault(k, []).extend(vs)
            for k, ws in why.items():
                reasoning.setdefault(k, []).extend(ws)
        strict = 1.0 if all(s.get("all_pass") for s in agg["per_judge"].values()) else 0.0
        grading, issue = check_grading_record(d, dual)
        return Run(task, config, ts, d, float(agg["dual_all_pass_rate"]),
                   sum(fracs) / len(fracs), n, list(agg["per_judge"]), verdicts, reasoning, metrics,
                   strict_pass=strict, grading=grading, grading_issue=issue, lab_core_version=_record_version(d),
                   criteria_sha256=_criteria_hash(grading))
    if any(d.glob("scores_*.json")):
        return Incomplete(task, config, ts, d, "grading_incomplete")
    return Incomplete(task, config, ts, d, "ungraded")


def scan_results(results_root: Path) -> tuple[list[Run], list[Incomplete]]:
    """Every run under results_root: complete ones as Run, the rest as Incomplete."""
    root = Path(results_root)
    runs: list[Run] = []
    incomplete: list[Incomplete] = []
    skills: dict[Path, tuple[str, ...] | None] = {}
    for d in _run_dirs(root):
        rel = d.relative_to(root).as_posix()
        try:
            cfg = _read_json(d / "config.json") if (d / "config.json").exists() else None
        except _Corrupt:
            incomplete.append(Incomplete("?", "?", rel, d, "corrupt_json"))
            continue
        sk = (cfg or {}).get("skills")
        skills[d] = tuple(sorted(sk)) if isinstance(sk, list) else None
        ident = _identity(d, root, cfg)
        if ident is None:
            incomplete.append(Incomplete("?", "?", rel, d, "unrecognized_layout"))
            continue
        try:
            if not (d / "metrics.json").exists():
                incomplete.append(Incomplete(*ident, d, "agent_incomplete"))
                continue
            metrics = _read_json(d / "metrics.json")
            item = _load(d, ident, metrics)
        except (_Corrupt, KeyError, TypeError, ValueError, ZeroDivisionError, AttributeError):
            incomplete.append(Incomplete(*ident, d, "corrupt_json"))
            continue
        (runs if isinstance(item, Run) else incomplete).append(item)
    # Same label, different skill sets: different experiments. Never pool them silently.
    # Unknown skill sets (no config.json) never trigger a split: a crashed run must not rename
    # its whole configuration. When a split happens, an unknown run joins the most common set.
    by_label: dict[str, Counter] = {}
    for item in [*runs, *incomplete]:
        sk = skills.get(item.path)
        if sk is not None:
            by_label.setdefault(item.config, Counter())[sk] += 1
    for item in [*runs, *incomplete]:
        known = by_label.get(item.config)
        if known and len(known) > 1:
            sk = skills.get(item.path)
            if sk is None:
                sk = known.most_common(1)[0][0]
            item.config += f" [skills: {','.join(sk) if sk else 'none'}]"
    return runs, incomplete


def load_results(results_root: Path) -> list[Run]:
    """Completed runs only. Prefer scan_results() in anything that reports numbers."""
    return scan_results(results_root)[0]


def describe_ungraded_by_tabco(runs: list[Run]) -> str:
    """Warning for runs without a valid grading record of `python -m tabco.grade`: their judge
    saw a different rendering of .xlsx deliverables, so they must not be pooled with patched runs
    (the pooling CLIs refuse to, unless --allow-mixed). Also warns when the runs of one
    configuration name different lab-core versions in their records."""
    lines = []
    missing = [r for r in runs if r.grading is None]
    if missing:
        by = Counter((r.config, r.grading_issue or "missing") for r in missing)
        lines += [f"WARNING: {len(missing)} run(s) have no valid grading.json (not graded by the current "
                  "`python -m tabco.grade`; the judge's view of .xlsx deliverables may differ):"]
        lines += [f"  {cfg}: {n} {GRADING_ISSUES.get(issue, issue)}" for (cfg, issue), n in sorted(by.items())]
    versions: dict[str, set[str]] = {}
    for r in runs:
        if r.lab_core_version is not None:
            versions.setdefault(r.config, set()).add(r.lab_core_version)
    for cfg, vs in sorted(versions.items()):
        if len(vs) > 1:
            lines.append(f"WARNING: {cfg}: runs graded with different lab-core versions ({', '.join(sorted(vs))}); "
                         "a lab-core bump is score-impacting (CHANGELOG)")
    return "\n".join(lines)


def mixed_grading(runs: list[Run]) -> bool:
    """True when the runs mix valid tabco.grade records with runs that have none."""
    return len({r.grading is None for r in runs}) > 1


class MixedGradingError(ValueError):
    """Runs with and without a valid tabco.grade record would be pooled (pass --allow-mixed)."""


def criteria_hash_report(pools: dict[str, list[Run]]) -> tuple[list[str], list[str]]:
    """(differing, unknown) for the tasks with two or more runs in a pool: tasks whose runs name
    different criteria hashes (graded against different rubrics), and tasks with runs whose hash is
    unknown (no valid record, or a record from before round 5), so the check cannot be made."""
    differing, unknown = [], []
    for name, rs in sorted(pools.items()):
        by_task: dict[str, list[Run]] = defaultdict(list)
        for r in rs:
            by_task[r.task].append(r)
        for task, trs in sorted(by_task.items()):
            if len(trs) < 2:
                continue
            known = sorted({r.criteria_sha256 for r in trs if r.criteria_sha256})
            n_unknown = sum(r.criteria_sha256 is None for r in trs)
            if len(known) > 1:
                differing.append(f"{name}: {task}: {len(known)} different criteria hashes "
                                 f"({', '.join(h[:12] for h in known)})")
            elif n_unknown:
                unknown.append(f"{name}: {task}: {n_unknown} of {len(trs)} run(s)")
    return differing, unknown


def require_consistent_grading(pools: dict[str, list[Run]], allow_mixed: bool = False) -> str:
    """The one rule every CLI that pools runs applies (tabco-stats, tabco-agreement,
    tabco-failures): runs graded by plain lab-core (no valid grading.json) are never pooled with
    runs graded by `python -m tabco.grade`, and runs of one task whose records name different
    criteria hashes (the rubric changed between them) are never pooled either. `pools` maps a
    label (a configuration, a comparison, "all runs") to the runs that would be pooled under it.
    Raises MixedGradingError unless allow_mixed; with allow_mixed returns the warning to print.
    Runs whose criteria hash is unknown are warned about, never refused ("" when there is
    nothing to say)."""
    mixed = sorted(name for name, rs in pools.items() if mixed_grading(rs))
    differing, unknown = criteria_hash_report(pools)
    detail = "; ".join(f"{name}: {sum(r.grading is None for r in pools[name])} of {len(pools[name])} run(s) "
                       "without a valid record" for name in mixed)
    if (mixed or differing) and not allow_mixed:
        reasons = []
        if mixed:
            reasons.append(f"runs graded by plain lab-core (no valid grading.json) with runs graded by "
                           f"`python -m tabco.grade` ({detail})")
        if differing:
            reasons.append(f"runs of one task graded against different criteria ({'; '.join(differing)}): the "
                           "rubric changed between them (CHANGELOG)")
        raise MixedGradingError(
            f"refusing to pool {' or '.join(reasons)}. Re-grade them with tabco.grade, or pass --allow-mixed to "
            "pool them anyway.")
    lines = []
    if mixed:
        lines.append(f"WARNING: --allow-mixed: pooling runs with and without a valid tabco.grade record ({detail})")
    if differing:
        lines.append(f"WARNING: --allow-mixed: pooling runs of one task graded against different criteria "
                     f"({'; '.join(differing)})")
    if unknown:
        lines.append("WARNING: cannot check that these runs were graded against the same criteria: their "
                     "criteria hash is unknown (no valid grading.json, or one written before tabco.grade "
                     f"recorded criteria_sha256) ({'; '.join(unknown)})")
    return "\n".join(lines)


def describe_incomplete(incomplete: list[Incomplete]) -> str:
    """One-paragraph warning for CLIs; empty string when nothing is missing."""
    if not incomplete:
        return ""
    by = Counter((i.config, i.reason) for i in incomplete)
    lines = [f"WARNING: {len(incomplete)} run(s) excluded because they did not finish cleanly "
             "(rates below cover completed runs only):"]
    lines += [f"  {cfg}: {n} {reason}" for (cfg, reason), n in sorted(by.items())]
    return "\n".join(lines)
