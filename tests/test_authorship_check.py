"""The authorship check: the owner is the only author and committer, with no co-author trailer or
"Generated with" line (D-066)."""

import os
import subprocess

import pytest

from src.authorship_check import OWNER, commits, problems


def _git(repo, *args, env=None):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)


@pytest.fixture()
def repo(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.name", OWNER[0])
    _git(tmp_path, "config", "user.email", OWNER[1])
    (tmp_path / "a.txt").write_text("a\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "First commit")
    return tmp_path


def test_owner_only_history_passes(repo):
    assert problems(commits(repo)) == []


def test_other_author_committer_trailer_and_generated_line_fail(repo):
    env = {**os.environ, "GIT_AUTHOR_NAME": "Someone Else", "GIT_AUTHOR_EMAIL": "else@example.invalid",
           "GIT_COMMITTER_NAME": "Bot", "GIT_COMMITTER_EMAIL": "bot@example.invalid"}
    (repo / "b.txt").write_text("b\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "Second\n\nGenerated with some tool\n\nCo-Authored-By: X <x@example.invalid>",
         env=env)
    found = " | ".join(problems(commits(repo)))
    assert "author is Someone Else" in found and "committer is Bot" in found
    assert "Co-Authored-By" in found and "Generated with" in found


@pytest.mark.skipif(bool(os.environ.get("CI")), reason="CI checkouts can add merge commits made by the CI service")
def test_this_repository_has_one_author():
    assert problems(commits()) == []
