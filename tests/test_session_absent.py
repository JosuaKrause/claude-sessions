import json

from conftest import Home, needs_jq

pytestmark = needs_jq


def absent(home: Home, *sessions: dict[str, object]) -> bool:
    (home.path / "sessions.json").write_text(json.dumps(sessions))
    home.fake("claude", f"cat '{home.path}/sessions.json'")
    return home.run("claude-session-absent", "alpha").returncode == 0


def test_only_the_session_started_last_counts(home: Home) -> None:
    other = {"id": "0", "name": "alpha", "cwd": "/repo", "pid": 1}
    assert absent(home, other)
    home.run("claude-session-current", "set", "alpha", "1")
    assert absent(home, other)
    assert absent(home, {"id": "1"})  # no pid: stopped
    assert not absent(home, other, {"id": "1", "pid": 1})
    home.run("claude-session-current", "set", "alpha", "2")
    assert absent(home, other, {"id": "1", "pid": 1})


def test_a_session_from_before_the_last_boot_does_not_count(home: Home) -> None:
    home.run("claude-session-current", "set", "alpha", "1")
    home.restart()
    assert absent(home, {"id": "1", "pid": 1})


def test_nothing_starts_during_maintenance(home: Home) -> None:
    home.maintenance("on")
    assert not absent(home)
    home.run_out()
    assert absent(home)


def test_nothing_starts_when_it_is_unclear_what_runs(home: Home) -> None:
    home.run("claude-session-current", "set", "alpha", "1")
    home.fake("claude", "exit 1")
    assert home.run("claude-session-absent", "alpha").returncode == 1
    home.run("claude-session-current", "set", "alpha", "unknown")
    assert not absent(home)
