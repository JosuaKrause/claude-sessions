import json
from collections.abc import Mapping
from pathlib import Path

import pytest
from conftest import Home, needs_jq

pytestmark = needs_jq


@pytest.fixture
def repo(home: Home) -> Path:
    """A project folder, with a fake `claude` that notes what it is started with."""
    log, sessions = home.path / "started", home.path / "sessions.json"
    home.fake(
        "claude",
        f"""if [ "$1" = agents ]; then cat '{sessions}'; else echo "$PWD|$*" >> '{log}'; fi""",
    )
    home.fake("curl", "exit 0")
    home.fake("sleep", "exit 0")
    home.env["CLAUDE_START_NETWORK_TRIES"] = "2"
    folder = home.path / "repo"
    folder.mkdir()
    return folder


def started(home: Home, repo: Path, *sessions: Mapping[str, object]) -> str:
    (home.path / "sessions.json").write_text(json.dumps(sessions))
    home.run("claude-start-session", "homemng", str(repo), "read this; don't split it")
    log = home.path / "started"
    return log.read_text() if log.exists() else ""


def test_starts_one_session_in_the_folder(home: Home, repo: Path) -> None:
    stopped = {"name": "homemng", "cwd": str(repo), "state": "stopped"}
    elsewhere = {"name": "x", "cwd": "/elsewhere", "pid": 1}
    expected = f"{repo.resolve()}|--bg -n homemng read this; don't split it\n"
    assert started(home, repo, stopped, elsewhere) == expected


@pytest.mark.parametrize("kind", ["background", "interactive"])
def test_no_second_session(home: Home, repo: Path, kind: str) -> None:
    live = {"name": "x", "cwd": str(repo.resolve()), "pid": 1, "kind": kind}
    assert started(home, repo, live) == ""


def test_not_without_network(home: Home, repo: Path) -> None:
    home.fake("curl", "exit 7")
    assert started(home, repo) == ""


def test_not_when_maintenance_starts_during_the_wait(home: Home, repo: Path) -> None:
    home.maintenance("on")
    assert started(home, repo) == ""


def test_needs_all_arguments(home: Home, repo: Path) -> None:
    assert home.run("claude-start-session", "homemng", str(repo)).returncode == 2
