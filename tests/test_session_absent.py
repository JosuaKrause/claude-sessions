import json

import pytest
from conftest import Home, needs_jq

pytestmark = needs_jq


def absent(home: Home, *sessions: dict[str, object]) -> bool:
    (home.path / "sessions.json").write_text(json.dumps(sessions))
    home.fake("claude", f"cat '{home.path}/sessions.json'")
    return home.run("claude-session-absent", "homemng", "/repo").returncode == 0


def test_absent_without_a_live_session(home: Home) -> None:
    assert absent(home)
    assert absent(home, {"name": "homemng", "cwd": "/repo"})  # no pid: stopped


@pytest.mark.parametrize(
    "session",
    [
        {"name": "homemng", "cwd": "/elsewhere"},
        {"name": "x", "cwd": "/repo"},
        {"name": "x", "cwd": "/repo/.claude/worktrees/y"},
    ],
)
def test_a_live_session_by_name_or_folder_counts(home: Home, session: dict[str, object]) -> None:
    assert not absent(home, {**session, "pid": 1})


def test_a_similar_folder_is_another_project(home: Home) -> None:
    assert absent(home, {"name": "x", "cwd": "/repo2", "pid": 1})


def test_nothing_starts_during_maintenance(home: Home) -> None:
    home.maintenance("on")
    assert not absent(home)
    home.run_out()
    assert absent(home)


def test_nothing_starts_when_the_sessions_cannot_be_listed(home: Home) -> None:
    home.fake("claude", "exit 1")
    assert home.run("claude-session-absent", "homemng", "/repo").returncode == 1
