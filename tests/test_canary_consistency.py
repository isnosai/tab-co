"""Every canary string the repository publishes is the one the tooling checks (tabco.CANARY)."""

import re

from tabco import CANARY, REPO_ROOT

CANARY_LIKE = re.compile(r"[A-Z][A-Z-]* CANARY GUID [0-9a-f-]{36}")
ANY_GUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
FILES = ["README.md", "README.es.md", "docs/methodology.md", "LICENSE-DATA", "tasks/CANARY.txt"]
GUID = CANARY.rsplit(" ", 1)[-1]


def test_published_canaries_match_the_tooling():
    for name in FILES:
        p = REPO_ROOT / name
        assert p.exists(), f"{name} is listed as carrying the canary but does not exist"
        text = p.read_text(encoding="utf-8")
        found = CANARY_LIKE.findall(text)
        assert found, f"{name} names no canary"
        assert set(found) == {CANARY}, f"{name}: {sorted(set(found))}"
        # a bare stale GUID (without the "… CANARY GUID" prefix) is caught too (R2-CD-24)
        assert set(ANY_GUID.findall(text)) <= {GUID}, f"{name}: other GUIDs {sorted(set(ANY_GUID.findall(text)) - {GUID})}"


def test_data_license_asks_to_exclude_the_canary_and_names_tab_co():
    text = (REPO_ROOT / "LICENSE-DATA").read_text(encoding="utf-8")
    assert CANARY in text and "TAB-CO" in text and "LAB-CO" not in text


def _ci_jobs() -> dict[str, str]:
    """The jobs of .github/workflows/ci.yml, as text blocks (no YAML dependency)."""
    text = (REPO_ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    body = text.split("\njobs:\n", 1)[1]
    return dict(re.findall(r"(?m)^  ([\w-]+):\n((?:(?:    .*)?\n)*)", body))


def test_pdf_documents_are_scanned_in_ci_and_the_readmes_say_when():
    # R3-CD-09: only a job with the 'run' extra has pdfplumber; tabco-validate must run there,
    # or a committed .pdf without the canary is only a warning in CI.
    with_pdf = [job for job, block in _ci_jobs().items() if "--extra run" in block]
    assert with_pdf, "no CI job installs the 'run' extra"
    assert all("tabco-validate" in _ci_jobs()[job] for job in with_pdf), with_pdf
    for name in ("README.md", "README.es.md"):
        canary = next(p for p in (REPO_ROOT / name).read_text(encoding="utf-8").split("\n\n") if CANARY in p)
        assert "pdfplumber" in canary and "`run`" in canary, name
