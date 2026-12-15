"""The builder refuses a pandoc other than the one committed documents are built with.

Different pandoc versions write different .docx bytes, so a build or --check
with Homebrew's newer pandoc reported drift that was not in the sources
(R3-V-18). These tests put a fake pandoc on PATH; they need no real pandoc.
"""

import os
import stat

import pytest

from tabco import build_documents as bd


def _fake_pandoc(tmp_path, monkeypatch, first_line):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    exe = bindir / "pandoc"
    exe.write_text(f"#!/bin/sh\necho '{first_line}'\necho 'Features: +server +lua'\n", encoding="utf-8")
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(bindir))
    monkeypatch.setattr(bd, "authoring_tasks", lambda *a, **k: [])


@pytest.mark.skipif(os.name == "nt", reason="shell-script fake pandoc")
def test_reads_version_from_first_line(tmp_path, monkeypatch):
    _fake_pandoc(tmp_path, monkeypatch, "pandoc 3.10.1")
    assert bd.pandoc_version() == "3.10.1"


@pytest.mark.skipif(os.name == "nt", reason="shell-script fake pandoc")
@pytest.mark.parametrize("argv", [[], ["--check"]])
def test_wrong_version_is_refused(tmp_path, monkeypatch, capsys, argv):
    _fake_pandoc(tmp_path, monkeypatch, "pandoc 3.10.1")
    assert bd.main(argv) == 2
    err = capsys.readouterr().err
    assert "pandoc 3.10.1" in err and bd.REQUIRED_PANDOC in err


@pytest.mark.skipif(os.name == "nt", reason="shell-script fake pandoc")
def test_any_pandoc_overrides_with_warning(tmp_path, monkeypatch, capsys):
    _fake_pandoc(tmp_path, monkeypatch, "pandoc 3.10.1")
    assert bd.main(["--check", "--any-pandoc"]) == 0
    assert "not authoritative" in capsys.readouterr().err


@pytest.mark.skipif(os.name == "nt", reason="shell-script fake pandoc")
def test_required_version_runs(tmp_path, monkeypatch):
    _fake_pandoc(tmp_path, monkeypatch, f"pandoc {bd.REQUIRED_PANDOC}")
    assert bd.main(["--check"]) == 0


def test_missing_pandoc(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert bd.pandoc_version() is None
    assert bd.main([]) == 2
