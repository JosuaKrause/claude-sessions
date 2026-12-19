import json
import shutil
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
        f"""if [ "$1" = agents ]; then cat '{sessions}'; else
echo "$PWD|$*" >> '{log}'; echo "backgrounded · ${{NEW_ID-0a1b2c3d}} · cafe0000"; fi""",
    )
    home.fake("curl", "exit 0")
    home.fake("sleep", "exit 0")
    real = shutil.which("date")
    name_format = "'+%F %H:%M'"
    home.fake(
        "date", f'case "$*" in {name_format}) echo 2026-12-19 09:36 ;; *) exec {real} "$@" ;; esac'
    )
    home.env["CLAUDE_START_NETWORK_TRIES"] = "2"
    folder = home.path / "repo"
    folder.mkdir()
    return folder


def started(home: Home, repo: Path, *sessions: Mapping[str, object]) -> str:
    (home.path / "sessions.json").write_text(json.dumps(sessions))
    home.run("claude-start-session", "alpha", str(repo), "read this; don't split it")
    log = home.path / "started"
    return log.read_text() if log.exists() else ""


def test_starts_one_session_in_the_folder(home: Home, repo: Path) -> None:
    stopped = {"name": "alpha", "cwd": str(repo), "state": "stopped"}
    elsewhere = {"name": "x", "cwd": "/elsewhere", "pid": 1}
    expected = f"{repo.resolve()}|--bg -n alpha 2026-12-19 09:36 read this; don't split it\n"
    assert started(home, repo, stopped, elsewhere) == expected


def test_a_second_one_only_when_the_first_is_gone(home: Home, repo: Path) -> None:
    first = started(home, repo)
    assert home.run("claude-session-current", "of", "alpha").stdout == "0a1b2c3d\n"
    assert started(home, repo, {"id": "0a1b2c3d", "pid": 1}) == first
    assert started(home, repo, {"id": "0a1b2c3d"}) == first * 2
    home.restart()
    assert started(home, repo, {"id": "0a1b2c3d", "pid": 1}) == first * 3


def test_not_again_and_again_when_the_id_is_unknown(home: Home, repo: Path) -> None:
    home.env["NEW_ID"] = "?"
    home.fake("claude", (home.bin / "claude").read_text().replace("cafe0000", "alpha"))
    assert started(home, repo) == started(home, repo) != ""


def test_not_without_network(home: Home, repo: Path) -> None:
    home.fake("curl", "exit 7")
    assert started(home, repo) == ""


def test_not_when_maintenance_starts_during_the_wait(home: Home, repo: Path) -> None:
    home.maintenance("on")
    assert started(home, repo) == ""


def test_needs_all_arguments(home: Home, repo: Path) -> None:
    assert home.run("claude-start-session", "alpha", str(repo)).returncode == 2
