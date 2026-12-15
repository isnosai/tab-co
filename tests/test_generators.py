"""The committed sources and rubrics are exactly what the in-repo generators write.

Each pilot task keeps its generators in authoring/<task>/generator/: documents.py writes
the generated document sources (the hand-maintained .md and .eml are left alone) and
rubric.py writes tasks/<task>/task.json and metadata.co.json from the reference
computation. Both run into a temporary copy; any byte of difference fails, so a hand edit
of a generated file (or a generator change without regeneration) cannot be committed.

The committed documents/ folder must hold exactly the files the generator writes plus the
ones its HAND_MAINTAINED tuple lists (R4-V-16): an orphan source, or a file the generator
stopped writing and someone now edits by hand, fails too.
"""

import ast
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tabco import AUTHORING_DIR, TASKS_DIR

TASKS = sorted(p.parent.relative_to(AUTHORING_DIR).as_posix() for p in AUTHORING_DIR.rglob("generator") if p.is_dir())


def hand_maintained(script: Path) -> tuple[str, ...]:
    """The HAND_MAINTAINED tuple of a documents generator, read without running it."""
    for node in ast.parse(script.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "HAND_MAINTAINED" for t in node.targets):
            return tuple(ast.literal_eval(node.value))
    raise AssertionError(f"{script}: declares no HAND_MAINTAINED tuple")


def source_set_problems(committed: set[str], written: set[str], hand: set[str]) -> list[str]:
    """documents/ must hold exactly the generated files plus the HAND_MAINTAINED ones."""
    out = []
    if hand & written:
        out.append(f"HAND_MAINTAINED lists files the generator writes: {sorted(hand & written)}")
    if hand - committed:
        out.append(f"HAND_MAINTAINED files missing: {sorted(hand - committed)}")
    if written - committed:
        out.append(f"generator writes files that are not committed: {sorted(written - committed)}")
    if committed - written - hand:
        out.append(f"committed but neither generated nor HAND_MAINTAINED: {sorted(committed - written - hand)} "
                   "(an orphan, or a file the generator stopped writing)")
    return out


def _run(script: Path, *args: str) -> None:
    subprocess.run([sys.executable, "-I", str(script), *args], check=True, capture_output=True, text=True)


def test_every_pilot_task_has_generators():
    assert len(TASKS) >= 2
    for t in TASKS:
        assert (AUTHORING_DIR / t / "generator" / "documents.py").is_file()
        assert (AUTHORING_DIR / t / "generator" / "rubric.py").is_file()


@pytest.mark.parametrize("task", TASKS)
def test_documents_generator_reproduces_committed_sources(task, tmp_path):
    src = AUTHORING_DIR / task
    dst = tmp_path / "task"
    dst.mkdir()
    _run(src / "generator" / "documents.py", str(dst))
    written = sorted(p for p in (dst / "documents").iterdir() if p.is_file())
    assert written, task
    for p in written:
        committed = src / "documents" / p.name
        assert committed.is_file(), f"{task}: generator writes {p.name}, which is not committed"
        assert p.read_bytes() == committed.read_bytes(), f"{task}: {p.name} differs from its generator"
    hand = set(hand_maintained(src / "generator" / "documents.py"))
    committed = {p.name for p in (src / "documents").iterdir() if p.is_file()}
    problems = source_set_problems(committed, {p.name for p in written}, hand)
    assert not problems, f"{task}: " + "; ".join(problems)


@pytest.mark.parametrize("task", TASKS)
def test_rubric_generator_reproduces_committed_task(task, tmp_path):
    root = tmp_path / "repo"
    shutil.copytree(AUTHORING_DIR / task, root / "authoring" / task,
                    ignore=shutil.ignore_patterns("__pycache__"))
    _run(root / "authoring" / task / "generator" / "rubric.py", str(root))
    for name in ("task.json", "metadata.co.json"):
        fresh = (root / "tasks" / task / name).read_bytes()
        assert fresh == (TASKS_DIR / task / name).read_bytes(), f"{task}: {name} differs from its generator"


def test_orphan_or_dropped_source_fails():
    """R4-V-16: G1 (an orphan source) and G2 (the generator stops writing a file) are caught."""
    written, hand = {"a.xlsx.json", "b.xlsx.json"}, {"c.eml"}
    assert source_set_problems(written | hand, written, hand) == []
    assert "orphan.xlsx.json" in source_set_problems(written | hand | {"orphan.xlsx.json"}, written, hand)[0]
    assert "b.xlsx.json" in source_set_problems(written | hand, written - {"b.xlsx.json"}, hand)[0]
    assert source_set_problems(written, written, hand)  # a HAND_MAINTAINED file was deleted
    assert source_set_problems(written | hand, written, hand | {"a.xlsx.json"})  # listed and generated
