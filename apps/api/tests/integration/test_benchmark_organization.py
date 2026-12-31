"""The organisational and SLA benchmark script (Phase 07), run as the owner runs it, in its short
trial and on small logs.

The trial runs every section of the script, not only one, so that no statement of it reaches the
owner unrun. It measures no target. The script creates and drops its own databases on the test
server; this test asks for those that its ledger names and expects none of them to be left. It
searches everything that the run printed and wrote for a key, for the identity of a computation
and for a line that a secret scan reads as a secret.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

pytestmark = pytest.mark.integration

REPOSITORY = Path(__file__).resolve().parents[4]
SCRIPT = REPOSITORY / "scripts" / "benchmark_organization.py"
SECTIONS = [
    "log:itsm",
    "log:o2c",
    "log:onboarding",
    "log:itsm-dates",
    "limits",
    "long-names",
    "import",
]
# A name that says secret, an assignment, and a value: what a secret scan looks for.
SECRET_LIKE = re.compile(
    r"(?i)(?:key|secret|token|passw|credential|api|auth|access)[\w.\- \t]{0,20}"
    r"""['"]?\s*(?:=|:|=>)\s*['"]?(?=[\w./+=-]{0,40}[A-Za-z])[\w./+=-]{10,}"""
)


def _script(*arguments: str, **variables: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, str(SCRIPT), *arguments],
        capture_output=True,
        text=True,
        check=False,
        timeout=1800,
        env={**os.environ, **variables},
    )


def test_the_redaction_of_the_benchmark_leaves_no_secret_in_a_text() -> None:
    found = _script("--self-test")

    assert (found.returncode, found.stdout) == (0, "self-test ok\n")


def test_the_trial_passes_prints_no_secret_and_leaves_no_database(
    empty_database_url: str, redis_url: str, tmp_path: Path
) -> None:
    administration = make_url(empty_database_url).set(database="postgres")

    found = _script(
        "--trial",
        "--events",
        "2000",
        "--work",
        str(tmp_path),
        PULSE_BENCH_DATABASE_URL=administration.render_as_string(hide_password=False),
        PULSE_REDIS_URL=redis_url,
    )

    said = found.stdout + found.stderr
    assert found.returncode == 0, said[-6000:]
    assert found.stdout.splitlines()[-1] == "PASS"

    (report,) = tmp_path.glob("trial-*.md")
    (raw,) = tmp_path.glob("trial-*.json")
    written = report.read_text() + raw.read_text()
    assert "**Verdict of the run: PASS.**" in written
    measured = json.loads(raw.read_text())["sections"]
    assert sorted(measured) == sorted(SECTIONS)
    # The pseudonymised server was asked, and showed codes.
    assert measured["log:o2c"]["modes_confirmed"] is True
    assert measured["log:o2c"]["pages"]["pseudonymised"]

    # Every key that the script builds begins with this.
    for hidden in ("bench-built-", "cache_key", "PULSE_RESOURCE_PSEUDONYM_KEY"):
        assert hidden not in said + written, hidden
    assert SECRET_LIKE.findall(said + written) == []

    named = (tmp_path / "databases.ledger").read_text().split()
    assert named
    engine = create_engine(administration)
    with engine.connect() as connection:
        existing = set(connection.scalars(text("SELECT datname FROM pg_database")))
    engine.dispose()
    assert sorted(set(named) & existing) == []
