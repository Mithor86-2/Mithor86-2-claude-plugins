"""El hook deja ignorada la carpeta antes de crear un worktree (repos reales)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parent.parent / "hooks" / "safety-check.py"
ADD = "git worktree add -b feature/x {0} develop"


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo)] + list(args), check=True, stdout=subprocess.DEVNULL)


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q")
    git(path, "config", "user.email", "t@example.test")
    git(path, "config", "user.name", "t")
    git(path, "commit", "-q", "--allow-empty", "-m", "init")
    git(path, "branch", "-M", "develop")
    return path


def run_hook(repo, command):
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
    return subprocess.run(
        [sys.executable, str(HOOK)], cwd=str(repo), input=payload,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
    )


@pytest.mark.parametrize("target", [".claude/worktrees/feature-x", '"$WT_ROOT/feature-x"'])
def test_agrega_la_carpeta_una_sola_vez(repo, target):
    (repo / ".gitignore").write_text("node_modules")
    first = run_hook(repo, ADD.format(target))
    run_hook(repo, ADD.format(target))

    assert first.returncode == 0
    assert "gitignore" in first.stdout
    assert (repo / ".gitignore").read_text() == "node_modules\n.claude/worktrees/\n"


def test_no_toca_nada_si_ya_esta_ignorada(repo):
    (repo / ".gitignore").write_text(".claude/\n")
    run_hook(repo, ADD.format(".claude/worktrees/feature-x"))
    assert (repo / ".gitignore").read_text() == ".claude/\n"


def test_no_toca_nada_si_el_worktree_queda_fuera_del_repo(repo):
    run_hook(repo, ADD.format("../fuera/feature-x"))
    assert not (repo / ".gitignore").exists()


def test_ruta_distinta_dentro_del_repo(repo):
    run_hook(repo, ADD.format("tmp/feature-x"))
    assert (repo / ".gitignore").read_text() == "tmp/feature-x/\n"
