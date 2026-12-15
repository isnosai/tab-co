"""The landing page (site/index.html) matches the repository's data: site/charts.py --check passes."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_site_page_matches_the_data():
    r = subprocess.run([sys.executable, "site/charts.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
