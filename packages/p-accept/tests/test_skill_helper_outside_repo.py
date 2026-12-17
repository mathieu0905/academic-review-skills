"""The skill helper uses a repo venv and cache only when it runs from a P-Accept checkout."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from p_accept.cli import main

ROOT = Path(__file__).resolve().parents[1]
BASH = "/bin/bash"

pytestmark = pytest.mark.skipif(not Path(BASH).exists(), reason="/bin/bash not available")


def _stub(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)


def _run(helper: Path, home: Path, bin_dir: Path) -> list[str]:
    env = {**os.environ, "HOME": str(home), "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"}
    proc = subprocess.run([BASH, str(helper), "cand.pdf", "refs", "ICLR"], env=env, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.splitlines()


def test_installed_helper_does_not_treat_home_as_repo(tmp_path: Path) -> None:
    home = tmp_path / "home"
    assert main(["install-skill", "--agent", "claude", "--home", str(home)]) == 0
    helper = home / ".claude" / "skills" / "p-accept" / "scripts" / "run_p_accept.sh"
    _stub(home / ".venv" / "bin" / "p-accept", "echo HOME_VENV")
    bin_dir = tmp_path / "bin"
    _stub(bin_dir / "p-accept", 'for a in "$@"; do echo "$a"; done')

    args = _run(helper, home, bin_dir)
    assert "HOME_VENV" not in args
    assert args[0] == "evaluate"
    assert "--checkpoint" not in args


def test_checkout_helper_keeps_repo_venv_and_cache(tmp_path: Path) -> None:
    repo = tmp_path / "P-Accept"
    helper = repo / ".agents" / "skills" / "p-accept" / "scripts" / "run_p_accept.sh"
    helper.parent.mkdir(parents=True)
    shutil.copy(ROOT / ".agents" / "skills" / "p-accept" / "scripts" / "run_p_accept.sh", helper)
    (repo / "pyproject.toml").write_text("[project]\nname = \"p-accept\"\n")
    _stub(repo / ".venv" / "bin" / "p-accept", 'echo REPO_VENV; for a in "$@"; do echo "$a"; done')
    bin_dir = tmp_path / "bin"
    _stub(bin_dir / "p-accept", "echo PATH_STUB")

    args = _run(helper, tmp_path / "home", bin_dir)
    assert args[0] == "REPO_VENV"
    assert args[args.index("--checkpoint") + 1] == str(repo / "results" / "raw_evals" / "skill_eval_cache.jsonl")
